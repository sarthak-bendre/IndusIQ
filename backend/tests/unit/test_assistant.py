"""What the assistant does with the replies of the language model."""

import pytest

from app.core.errors import AppError
from app.core.permissions import PermissionCode
from app.integrations.llm import LlmError
from app.services import assistant
from app.services.assistant_finding import Found
from app.services.assistant_topics import TOPICS
from tests.fake_llm import FakeLlm

SENTENCES = (
    "It is in the main store.",
    "It is below its safety stock.",
    "PP-0001 needs it.",
    "Enough is on order.",
)
FOUND = Found("12 pcs of BRG-6205 are in stock.", "/materials/1", sentences=SENTENCES)


def explain(*chosen, found=FOUND):
    return assistant.explain(FakeLlm(sentences=chosen), "How many BRG-6205?", found)


def test_the_model_chooses_the_sentences_but_not_their_order():
    assert explain(4, 1) == ["It is in the main store.", "Enough is on order."]


def test_only_sentences_that_exist_are_shown_and_only_once():
    assert explain(4, 4, 99, 0, -1) == ["Enough is on order."]
    assert explain(1, 2, 3, 4) == list(SENTENCES[:3])
    assert explain() == []


def test_with_one_sentence_there_is_nothing_to_choose():
    llm = FakeLlm()
    assert assistant.explain(llm, "How many?", Found("12 pcs", "/", sentences=SENTENCES[:1])) == [SENTENCES[0]]
    assert assistant.explain(llm, "How many?", Found("12 pcs", "/")) == []
    assert llm.seen == []


@pytest.mark.parametrize("reply", ["The stock is 99 pcs.", "{}", '{"sentences": ["It costs 5"]}'])
def test_words_of_the_model_are_never_shown(reply):
    llm = FakeLlm()
    llm.chosen = reply
    with pytest.raises(LlmError):
        assistant.explain(llm, "How many?", FOUND)


def test_the_model_can_pick_every_topic_and_nothing_else():
    allowed = assistant.SORTED_SCHEMA["properties"]["topic"]["enum"]
    assert allowed == [*TOPICS, "other"]
    assert all(f"- {name}: " in assistant.SORTING for name in allowed)


def test_every_topic_needs_a_permission_and_has_an_example():
    for topic in TOPICS.values():
        assert topic.permissions and PermissionCode.ASSISTANT_ASK not in topic.permissions
        assert topic.example.endswith("?")


def test_an_unreadable_choice_of_topic_is_not_supported():
    llm = FakeLlm()
    llm.sorted = "I would say it is about stock"
    assert assistant.sort(llm, "How many?").topic == "other"


def test_without_the_model_the_question_fails_plainly():
    llm = FakeLlm()
    llm.is_off = True
    with pytest.raises(AppError) as error:
        assistant.sort(llm, "How many?")
    assert (error.value.code, error.value.status_code) == ("assistant_unavailable", 503)
