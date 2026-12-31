"""Answers a question in plain words, in the steps of the roadmap.

1. The language model picks a topic from a fixed list and copies out what the question names.
2. This code checks both. What is not on the list is not supported, and what is not in the question
   does not count.
3. The person needs the permission of the topic. Without it, nothing is looked up.
4. The topic asks the same service as its page.
5. The topic also writes true sentences about its figures. The model gets those, and nothing else, and
   chooses the ones that answer the question.
6. They are shown beside the figures, the filters and the dates.

The model does not write the sentences itself. When it did, about one explanation in three was wrong: it
called a low stock sufficient, or a good supplier the worst, with numbers that were all correct. Now it
can choose badly, but it cannot say anything that is not so.

The model never sees the database, never calculates, and cannot change anything. While it is working, no
database connection is held.
"""

import logging

from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.core import words
from app.core.dates import company_today
from app.core.errors import AppError
from app.integrations.llm import Llm, LlmError
from app.repositories import master_data
from app.schemas.analytics import MOST_DAYS, Period, usual_period
from app.schemas.assistant import Answer, AnswerStatus, AssistantInfo, Column, Fact, Figures
from app.schemas.auth import CurrentUser
from app.services import assistant_text, audit
from app.services.assistant_finding import Asked, Found
from app.services.assistant_topics import TOPICS, Topic

logger = logging.getLogger(__name__)

OTHER = "other"
ROWS_SHOWN = 10
SENTENCES_SHOWN = 3

CANNOT_ACT = "The assistant only answers questions. It cannot create, approve, change or send anything."
NOT_SUPPORTED = "The assistant cannot answer this. It knows about stock, purchasing and suppliers in IndusIQ."
NO_FORECASTS = "The assistant only knows what is on record. It makes no forecasts."

SORTING = f"""You sort questions for a factory's stock and purchasing system. Reply with JSON only.

topic: the one that fits the question.
{chr(10).join(f"- {name}: {topic.meaning}" for name, topic in TOPICS.items())}
- {OTHER}: everything else, such as general knowledge, people, salaries, sales, customers, passwords, \
forecasts, or a request to do something

material: the code or name of the material, copied from the question. Empty if it names none.
supplier: the name of the supplier company, copied from the question. Empty if it names none.

Examples:
"What did we spend this quarter?" {{"topic": "spending", "material": "", "supplier": ""}}
"How much steel rod is left?" {{"topic": "material_stock", "material": "steel rod", "supplier": ""}}
"Is Patil Castings on time?" {{"topic": "supplier_delivery", "material": "", "supplier": "Patil Castings"}}
"Why will we run out of GSK-12?" {{"topic": "shortages", "material": "GSK-12", "supplier": ""}}
"Who won the cricket match?" {{"topic": "{OTHER}", "material": "", "supplier": ""}}"""
SORTED_SCHEMA = {
    "type": "object",
    "properties": {
        "topic": {"type": "string", "enum": [*TOPICS, OTHER]},
        "material": {"type": "string"},
        "supplier": {"type": "string"},
    },
    "required": ["topic", "material", "supplier"],
    "additionalProperties": False,
}

EXPLAINING = f"""A colleague asked a question about a factory's stock and purchasing. Below are the \
answer and a numbered list of further sentences, all of them true. Choose the sentences that help the \
colleague most, at most {SENTENCES_SHOWN}. Leave out what the answer says already. \
Reply with JSON only, with the numbers of the sentences."""


class Sorted(BaseModel):
    topic: str
    material: str = ""
    supplier: str = ""


class Chosen(BaseModel):
    sentences: list[int]


def get_info(llm: Llm, user: CurrentUser) -> AssistantInfo:
    return AssistantInfo(is_ready=llm.is_ready(), model=llm.model, examples=_examples(user))


def ask(session: Session, llm: Llm, user: CurrentUser, question: str) -> Answer:
    if assistant_text.asks_to_act(question):
        return _without_figures(session, user, OTHER, AnswerStatus.NOT_SUPPORTED, CANNOT_ACT)

    session.rollback()  # Returns the connection while the model reads the question.
    wanted = sort(llm, question)
    topic = TOPICS.get(wanted.topic)
    if topic is None:
        return _without_figures(session, user, OTHER, AnswerStatus.NOT_SUPPORTED, NOT_SUPPORTED)
    if not user.can(*topic.permissions):
        audit.record_denied(session, user.user_id, " or ".join(topic.permissions), f"assistant: {topic.title}")
        message = f"Your role does not include this topic: {topic.title.lower()}. Nothing was looked up."
        return _without_figures(session, user, None, AnswerStatus.NOT_ALLOWED, message, topic)

    answer, found = look_up(session, user, topic, question, wanted)
    if found is None:
        answer.examples = _examples(user)
    _record(session, user, wanted.topic, answer.status)
    session.commit()  # Returns the connection again while the model writes.
    if answer.status == AnswerStatus.ANSWERED:
        try:
            answer.explanation = explain(llm, question, found)
        except LlmError:
            answer.is_explained = False
    return answer


# Reading the question


def sort(llm: Llm, question: str) -> Sorted:
    try:
        reply = llm.reply(SORTING, question, SORTED_SCHEMA)
    except LlmError as error:
        message = "The assistant's language model is not answering, so it cannot read your question. "
        message += "Try again in a moment. All lists and reports still work."
        raise AppError("assistant_unavailable", message, status_code=503) from error
    try:
        return Sorted.model_validate_json(reply)
    except ValidationError:
        logger.warning("The language model sorted a question into something unreadable")
        return Sorted(topic=OTHER)


def look_up(
    session: Session, user: CurrentUser, topic: Topic, question: str, wanted: Sorted
) -> tuple[Answer, Found | None]:
    """The figures, or what is missing to find them. The person must be allowed to see the topic."""

    def without(status: AnswerStatus, message: str) -> tuple[Answer, None]:
        return Answer(status=status, topic=topic.title, message=message), None

    today = company_today()
    named = assistant_text.period_in(question, today)
    if named and named.from_date > today:
        return without(AnswerStatus.NO_DATA, f"There is nothing on record yet for {_days(named)}.")
    if named and named.days > MOST_DAYS:
        return without(AnswerStatus.UNCLEAR, "That is too long. Ask about three years at most.")

    follows = topic.follows
    is_ahead = assistant_text.looks_ahead(question)
    if is_ahead and "period" in follows:
        return without(AnswerStatus.NOT_SUPPORTED, NO_FORECASTS)

    materials = suppliers = None
    for kind, text in _names(question, wanted):
        found_materials, found_suppliers = _find(session, text)
        # The model often takes a supplier for a material, or the other way round.
        if found_materials and (kind == "material" or not found_suppliers):
            materials = found_materials
        elif found_suppliers:
            suppliers = found_suppliers
        else:
            return without(AnswerStatus.NO_DATA, f"No material or supplier matches “{text}”.")
    if topic.needs_material and materials is None:
        return without(AnswerStatus.UNCLEAR, "Which material? Write its code or its name, such as BRG-6205.")

    asked = Asked(
        period=named if named and "period" in follows else usual_period(),
        materials=materials if "material" in follows else None,
        suppliers=suppliers if "supplier" in follows else None,
    )
    found = topic.find(session, user, asked)
    filters = []
    if "material" in follows:
        codes = None if materials is None else [each.material_code for each in materials]
        filters.append(Fact(label="Material", value=_listed(codes)))
    if "supplier" in follows:
        names = None if suppliers is None else [each.name for each in suppliers]
        filters.append(Fact(label="Supplier", value=_listed(names)))
    if "period" in follows:
        filters.append(Fact(label="Dates", value=_days(asked.period)))
    else:
        filters.append(Fact(label="As of", value=words.day(today)))

    notes = []
    if named and "period" not in follows and named.to_date < today:
        notes.append("This is only known for today, not for an earlier time.")
    if is_ahead:
        notes.append("This is the state of today. It cannot be limited to a later time.")
    if materials is not None and asked.materials is None:
        notes.append("This covers all materials. It cannot be limited to one.")
    if suppliers is not None and asked.suppliers is None:
        notes.append("This covers all suppliers. It cannot be limited to one.")
    if number := assistant_text.document_in(question):
        notes.append(f"This is not limited to {number}. Open that record to see its details.")
    answer = Answer(
        status=AnswerStatus.ANSWERED if found.rows else AnswerStatus.NO_DATA,
        topic=topic.title,
        message=found.message,
        filters=filters,
        notes=notes,
        figures=Figures(
            facts=[Fact(label=label, value=value) for label, value in found.facts if value],
            columns=[Column(label=c.removeprefix("#"), is_number=c.startswith("#")) for c in found.columns],
            rows=[list(row) for row in found.rows[:ROWS_SHOWN]],
            total=len(found.rows),
            path=found.path,
        ),
    )
    return answer, found


def _names(question: str, wanted: Sorted) -> list[tuple[str, str]]:
    """What the model copied, if the question really says it, and a code that it overlooked."""
    found: dict[str, tuple[str, str]] = {}
    for kind in ("material", "supplier"):
        if text := assistant_text.name_in(question, getattr(wanted, kind)):
            found.setdefault(text.lower(), (kind, text))
    code = assistant_text.code_in(question)
    if code and not any(code.lower() in name for name in found):
        found[code.lower()] = ("material", code)
    return list(found.values())


def _find(session: Session, text: str) -> tuple[list, list]:
    search = assistant_text.search_words(text)
    if not search:
        return [], []
    materials = [
        each
        for each in master_data.materials_with(session, search)
        if assistant_text.has_words(f"{each.material_code} {each.material_name}", search)
    ]
    suppliers = [
        each
        for each in master_data.suppliers_with(session, search)
        if assistant_text.has_words(each.name, search)
    ]
    # BRG-6205 is not also BRG-6205-2RS.
    exact = [each for each in materials if each.material_code == text.upper()]
    return exact or materials, suppliers


def _days(period: Period) -> str:
    first, last = words.day(period.from_date), words.day(period.to_date)
    return first if first == last else f"{first} to {last}"


def _listed(names: list[str] | None) -> str:
    if names is None:
        return "All"
    shown = ", ".join(names[:3])
    return f"{shown} and {len(names) - 3} more" if len(names) > 3 else shown


# Explaining the result


def explain(llm: Llm, question: str, found: Found) -> list[str]:
    """The sentences that fit the question best, in the order in which they were written."""
    sentences = list(found.sentences)
    if len(sentences) <= 1:
        return sentences
    numbers = range(1, len(sentences) + 1)
    schema = {
        "type": "object",
        "properties": {
            "sentences": {
                "type": "array",
                "items": {"type": "integer", "enum": list(numbers)},
                "minItems": 1,
                "maxItems": SENTENCES_SHOWN,
            }
        },
        "required": ["sentences"],
        "additionalProperties": False,
    }
    listed = "\n".join(f"{number}. {sentence}" for number, sentence in enumerate(sentences, start=1))
    text = f"Question: {question}\nAnswer: {found.message}\n\nSentences:\n{listed}"
    try:
        chosen = Chosen.model_validate_json(llm.reply(EXPLAINING, text, schema)).sentences
    except ValidationError as error:
        raise LlmError("Unreadable choice") from error
    picked = [number for number in dict.fromkeys(chosen) if number in numbers]
    return [sentences[number - 1] for number in sorted(picked[:SENTENCES_SHOWN])]


# Everything around it


def _examples(user: CurrentUser) -> list[str]:
    return [topic.example for topic in TOPICS.values() if user.can(*topic.permissions)]


def _without_figures(
    session: Session,
    user: CurrentUser,
    recorded_as: str | None,
    status: AnswerStatus,
    message: str,
    topic: Topic | None = None,
) -> Answer:
    if recorded_as:
        _record(session, user, recorded_as, status)
        session.commit()
    title = topic.title if topic else None
    return Answer(status=status, topic=title, message=message, examples=_examples(user))


def _record(session: Session, user: CurrentUser, topic: str, status: AnswerStatus) -> None:
    """Never the question itself: people may type something private."""
    audit.record(
        session,
        user_id=user.user_id,
        action="asked",
        entity_type="assistant",
        entity_id=topic,
        after={"answer": status.value.replace("_", " ")},
    )
