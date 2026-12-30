"""Rules for BOMs, the lists of materials for one piece of a product.

A version is written as a draft and then activated. After that nobody can change it, because plans
rely on it: the next change is a new version.

Every change locks the product first, so two people cannot start or activate versions of one product
at the same time. That is what keeps at most one version active on any day.
"""

from collections.abc import Collection
from datetime import date, timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import AppError, invalid_field
from app.core.permissions import PermissionCode
from app.models import Bom, BomItem, Material, Product
from app.repositories import boms
from app.repositories.records import add, lock
from app.schemas.auth import CurrentUser
from app.schemas.common import Page, PageRequest, plain_number, to_page
from app.schemas.production import (
    BomCreate,
    BomInput,
    BomItemOut,
    BomOut,
    BomStatus,
    BomSummary,
    BomUpdate,
    SeenRevision,
)
from app.services import audit
from app.services.materials import check_whole


def list_boms(session: Session, page: PageRequest, product_id: int | None) -> Page[BomSummary]:
    found, total = boms.search(session, page, product_id)
    return to_page([BomSummary(**_summary(bom)) for bom in found], total, page)


def get_bom(session: Session, user: CurrentUser, bom_id: int) -> BomOut:
    return _to_out(find(session, bom_id), user)


# Writing


def create(session: Session, user: CurrentUser, data: BomCreate) -> BomOut:
    product = lock(session, Product, data.product_id)
    if product is None:
        raise invalid_field("product_id", "Choose a product from the list.")
    if not product.is_active:
        raise invalid_field("product_id", "This product is deactivated.")
    if drafts := boms.of_product(session, product.product_id, BomStatus.DRAFT):
        message = f"Version {drafts[0].version} is still a draft. Change that one instead."
        raise AppError("draft_exists", message)
    bom = Bom(
        product=product,
        version=boms.last_version(session, product.product_id) + 1,
        status=BomStatus.DRAFT,
        revision=1,
        created_by=user.user_id,
    )
    _fill(session, bom, data)
    add(session, bom)
    after = {field: value for field, value in _describe(bom).items() if value is not None}
    return _finish(session, user, bom, "created", after=after)


def update(session: Session, user: CurrentUser, bom_id: int, data: BomUpdate) -> BomOut:
    bom = _lock_draft(session, bom_id, data)
    before = _describe(bom)
    _fill(session, bom, data)
    if changed := audit.differences(before, _describe(bom)):
        bom.revision += 1
        return _finish(session, user, bom, "updated", **changed)
    return _finish(session, user, bom)


def activate(session: Session, user: CurrentUser, bom_id: int, seen: SeenRevision) -> BomOut:
    """Use this version from its first day on. The version before it ends the day before."""
    bom = _lock_draft(session, bom_id, seen)
    if not bom.product.is_active:
        raise AppError("not_ready", f"{bom.product.product_code} is deactivated.")
    require_active_materials([item.material for item in bom.items])
    after = {"effective_from": bom.effective_from.isoformat()}
    if active := boms.of_product(session, bom.product_id, BomStatus.ACTIVE):
        previous = active[-1]
        if previous.effective_from > bom.effective_from:
            raise AppError(
                "not_ready",
                f"Version {previous.version} already applies from a later day. Let this version start on"
                " that day or later, or retire the other one first.",
            )
        after["replaces"] = f"version {previous.version}"
        if previous.effective_from == bom.effective_from:
            # Not one day is left for it.
            previous.status = BomStatus.RETIRED
        elif previous.effective_to is None or previous.effective_to >= bom.effective_from:
            previous.effective_to = bom.effective_from - timedelta(days=1)
    bom.status = BomStatus.ACTIVE
    return _finish(session, user, bom, "activated", after=after)


def retire(session: Session, user: CurrentUser, bom_id: int) -> BomOut:
    """No new plan uses it. Confirmed plans keep it."""
    bom = _lock(session, bom_id)
    if bom.status != BomStatus.ACTIVE:
        raise AppError("wrong_status", "Only an active version can be retired.")
    bom.status = BomStatus.RETIRED
    return _finish(session, user, bom, "retired")


# Checks


def find(session: Session, bom_id: int) -> Bom:
    bom = boms.get(session, bom_id)
    if bom is None:
        raise AppError("not_found", "There is no such BOM.", status_code=404)
    return bom


def _lock(session: Session, bom_id: int) -> Bom:
    lock(session, Product, find(session, bom_id).product_id)
    # Read again: what was loaded before the lock can be out of date.
    return find(session, bom_id)


def _lock_draft(session: Session, bom_id: int, seen: SeenRevision) -> Bom:
    bom = _lock(session, bom_id)
    if bom.status != BomStatus.DRAFT:
        message = f"Version {bom.version} was already activated. Make a new version instead."
        raise AppError("wrong_status", message)
    if bom.revision != seen.revision:
        raise AppError(
            "changed_meanwhile", "Someone changed this BOM while you had it open. Look at it again."
        )
    return bom


def require_active_materials(materials: Collection[Material]) -> None:
    if inactive := sorted(material.material_code for material in materials if not material.is_active):
        verb = "is" if len(inactive) == 1 else "are"
        raise AppError("not_ready", f"{', '.join(inactive)} {verb} deactivated.")


def version_on(session: Session, product: Product, day: date) -> Bom:
    """The version that applies on this day."""
    bom = boms.active_on(session, [product.product_id], day).get(product.product_id)
    if bom is None:
        message = f"{product.product_code} has no active BOM on {day:%d %B %Y}."
        raise AppError("no_active_bom", message)
    return bom


def _fill(session: Session, bom: Bom, data: BomInput) -> None:
    current = {item.material_id: item for item in bom.items}
    items = []
    for index, wanted in enumerate(data.items):
        item = current.get(wanted.material_id)
        if item is None:
            material = session.get(Material, wanted.material_id)
            if material is None:
                raise invalid_field(f"items.{index}.material_id", "Choose a material from the list.")
            if not material.is_active:
                raise invalid_field(f"items.{index}.material_id", "This material is deactivated.")
            item = BomItem(material=material, material_id=material.material_id)
        check_whole(item.material.unit, **{f"items.{index}.quantity_per_unit": wanted.quantity_per_unit})
        item.quantity_per_unit = wanted.quantity_per_unit
        item.scrap_percent = wanted.scrap_percent
        items.append(item)
    bom.effective_from = data.effective_from
    bom.note = data.note
    bom.items = items


# What the audit log records


def _describe(bom: Bom) -> dict[str, Any]:
    return {
        "effective_from": bom.effective_from.isoformat(),
        "note": bom.note,
        "items": [_describe_item(item) for item in bom.items],
    }


def _describe_item(item: BomItem) -> str:
    text = f"{item.material.material_code} {plain_number(item.quantity_per_unit)} {item.material.unit}"
    return f"{text}, {plain_number(item.scrap_percent)}% scrap" if item.scrap_percent else text


def _finish(session: Session, user: CurrentUser, bom: Bom, action: str | None = None, **data) -> BomOut:
    if action is not None:
        audit.record(
            session,
            user_id=user.user_id,
            action=action,
            entity_type="bom",
            entity_id=bom.bom_id,
            entity_name=bom.title,
            **data,
        )
    session.commit()
    return get_bom(session, user, bom.bom_id)


# Responses


def _summary(bom: Bom) -> dict[str, Any]:
    return {
        "bom_id": bom.bom_id,
        "product_id": bom.product_id,
        "product_code": bom.product.product_code,
        "product_name": bom.product.product_name,
        "version": bom.version,
        "status": bom.status,
        "effective_from": bom.effective_from,
        "effective_to": bom.effective_to,
        "note": bom.note,
        "material_count": len(bom.items),
        "created_by_name": bom.creator.name,
        "created_at": bom.created_at,
    }


def _to_out(bom: Bom, user: CurrentUser) -> BomOut:
    actions = []
    if user.can(PermissionCode.PRODUCTION_MANAGE):
        actions = {BomStatus.DRAFT: ["edit", "activate"], BomStatus.ACTIVE: ["retire"]}.get(bom.status, [])
    return BomOut(
        **_summary(bom),
        revision=bom.revision,
        items=[
            BomItemOut(
                material_id=item.material_id,
                material_code=item.material.material_code,
                material_name=item.material.material_name,
                material_is_active=item.material.is_active,
                unit=item.material.unit,
                quantity_per_unit=item.quantity_per_unit,
                scrap_percent=item.scrap_percent,
            )
            for item in bom.items
        ],
        actions=actions,
    )
