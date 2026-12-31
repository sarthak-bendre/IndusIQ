"""The gate of the last phase: a backup restores, and every row is the same as before."""

import json
import zipfile

import pytest
from alembic import command

from app.core.config import MigrationSettings
from scripts.backup import DAILY, DAYS_TO_KEEP, connect_as_owner, save_now, save_today
from scripts.backup_file import BackupError, differences, read_contents
from scripts.restore import restore
from scripts.setup_database import TEST_APP, TEST_OWNER
from tests.integration.conftest import ok


@pytest.fixture
def settings(client):
    return MigrationSettings(db_owner_user=TEST_OWNER, db_app_user=TEST_APP)


def test_a_restored_backup_is_the_same_in_every_row(
    settings, alembic_config, admin, act, new_material, new_warehouse, tmp_path
):
    name = 'Seal "Sahyadri", 25 mm, नाशिक'
    material = new_material(material_name=name, unit="kg")
    ok(act("receipts", material["material_id"], warehouse_id=new_warehouse(), quantity="12.345"))
    # Such as a backup from before the last update.
    command.downgrade(alembic_config, "-1")
    path = tmp_path / "wanted.zip"
    saved = save_now(settings, path)
    command.upgrade(alembic_config, "head")

    later = new_material()
    before = restore(settings, path, tmp_path)

    # The API goes on by itself, with the records of the backup and without the later one.
    found = ok(admin.get(f"/api/materials/{material['material_id']}"))
    assert found["material_name"] == name
    assert admin.get(f"/api/materials/{later['material_id']}").status_code == 404
    with connect_as_owner(settings) as connection:
        assert differences(connection, saved) == []
        # What was there before the restore had the later material too.
        assert "MATERIALS" in differences(connection, read_contents(before))
        with connection.cursor() as cursor:
            cursor.execute("SELECT DISTINCT status, validated FROM user_constraints")
            assert cursor.fetchall() == [("ENABLED", "VALIDATED")]
            cursor.execute("SELECT DISTINCT generation_type FROM user_tab_identity_cols")
            assert cursor.fetchall() == [("ALWAYS",)]
    # The next record gets the next number.
    assert new_material()["material_id"] == later["material_id"]


def test_a_changed_or_unknown_file_changes_nothing(settings, admin, new_material, tmp_path):
    material = new_material()
    good, changed, newer = (tmp_path / f"{name}.zip" for name in ("good", "changed", "newer"))
    save_now(settings, good)
    with (
        zipfile.ZipFile(good) as source,
        zipfile.ZipFile(changed, "w") as one,
        zipfile.ZipFile(newer, "w") as two,
    ):
        for name in source.namelist():
            data = source.read(name)
            is_list = name == "backup.json"
            one.writestr(name, data.replace(b"Finance", b"Fiction") if name == "roles.csv" else data)
            two.writestr(name, json.dumps(json.loads(data) | {"revision": "9999"}) if is_list else data)
    (tmp_path / "text.zip").write_text("not a backup", encoding="utf-8")

    for name, reason in {
        "changed": "damaged",
        "newer": "newer version",
        "text": "not a backup",
        "missing": "no file",
    }.items():
        with pytest.raises(BackupError, match=reason):
            restore(settings, tmp_path / f"{name}.zip", tmp_path)
    assert ok(admin.get(f"/api/materials/{material['material_id']}"))


def test_one_backup_a_day_and_the_oldest_goes(settings, tmp_path):
    for day in range(1, DAYS_TO_KEEP + 1):
        (tmp_path / f"{DAILY}2020-01-{day:02}.zip").touch()
    mine = tmp_path / "indusiq-2019-01-01-101500.zip"
    mine.touch()

    today = save_today(settings, tmp_path)
    assert read_contents(today).rows > 0
    assert save_today(settings, tmp_path) is None
    daily = sorted(path.name for path in tmp_path.glob(f"{DAILY}*"))
    assert len(daily) == DAYS_TO_KEEP
    assert daily[0] == f"{DAILY}2020-01-02.zip" and daily[-1] == today.name
    assert mine.exists()
