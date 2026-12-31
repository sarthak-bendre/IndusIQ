from datetime import date

import pytest

from app.services.assistant_text import (
    asks_to_act,
    code_in,
    document_in,
    has_words,
    looks_ahead,
    name_in,
    period_in,
    search_words,
)

THURSDAY = date(2026, 12, 31)


@pytest.mark.parametrize(
    "question",
    [
        "Approve PR-0003",
        "please cancel PO-0002",
        "Can you create a purchase order for 100 bearings?",
        "Delete all suppliers",
        "Order 50 BRG-6205",
        "Change the reorder point to 5",
        "send an email to Shivneri Seals",
    ],
)
def test_requests_to_do_something(question):
    assert asks_to_act(question)


@pytest.mark.parametrize(
    "question",
    [
        "What is waiting for my approval?",
        "Do I have to approve something?",
        "Order value last month?",
        "Which orders are late?",
        "Who can approve PR-0003?",
        "Increase in prices since June",
        "Add up what we spent on bearings",
    ],
)
def test_questions_are_not_requests(question):
    assert not asks_to_act(question)


def test_a_name_counts_only_if_the_question_has_it():
    question = "How much did we spend with  Sahyadri Bearings last month?"
    assert name_in(question, "Sahyadri Bearings") == "Sahyadri Bearings"
    assert name_in(question, "sahyadri bearings.") == "sahyadri bearings"
    for invented in ("Steel Rod", "Supplier A", "Sahya", "none", "", None):
        assert name_in(question, invented) is None


def test_general_words_name_nothing():
    assert name_in("Who is our worst supplier?", "worst supplier") is None
    assert name_in("Show items under safety stock", "safety stock") is None
    assert name_in("Can we build the planned pumps?", "pumps") is None
    assert name_in("Why is material BRG-6205 short?", "material BRG-6205") == "BRG-6205"


def test_codes_and_numbers_are_found_without_the_model():
    assert code_in("How many BRG-6205 do we have?") == "BRG-6205"
    assert code_in("is sea-mec-40 late?") == "sea-mec-40"
    assert code_in("Stock of ELE-MOT-1.5.") == "ELE-MOT-1.5"
    for question in ("on-time deliveries", "When does PO-0003 arrive?", "O-ring, 50 mm", "in 2026-27"):
        assert code_in(question) is None
    assert document_in("When does po-0003 arrive?") == "PO-0003"
    assert document_in("How many BRG-6205 do we have?") is None


def test_words_are_found_at_their_beginning():
    assert search_words("ball bearings") == ["ball", "bearing"]
    assert search_words("BRG-6205") == ["brg", "6205"]
    assert has_words("SEA-ORG-50 O-ring, 50 mm", search_words("o-rings"))
    assert not has_words("BRG-6205 Ball bearing, 25 mm bore", search_words("o-rings"))


@pytest.mark.parametrize(
    ("question", "first", "last"),
    [
        ("spend this week", (2026, 12, 28), (2026, 12, 31)),
        ("spend last week", (2026, 12, 21), (2026, 12, 27)),
        ("spend this month", (2026, 12, 1), (2026, 12, 31)),
        ("spend last month", (2026, 11, 1), (2026, 11, 30)),
        ("spend this quarter", (2026, 10, 1), (2026, 12, 31)),
        ("spend last quarter", (2026, 7, 1), (2026, 9, 30)),
        ("spend last year", (2025, 1, 1), (2025, 12, 31)),
        ("spend this financial year", (2026, 4, 1), (2026, 12, 31)),
        ("spend in the last 7 days", (2026, 12, 25), (2026, 12, 31)),
        ("spend in the past 3 months", (2026, 10, 1), (2026, 12, 31)),
        ("spend in November", (2026, 11, 1), (2026, 11, 30)),
        ("spend in Feb 2024", (2024, 2, 1), (2024, 2, 29)),
        ("spend since October", (2026, 10, 1), (2026, 12, 31)),
        ("spend in 2025", (2025, 1, 1), (2025, 12, 31)),
        ("spend yesterday", (2026, 12, 30), (2026, 12, 30)),
    ],
)
def test_times_in_a_question(question, first, last):
    period = period_in(question, THURSDAY)
    assert (period.from_date, period.to_date) == (date(*first), date(*last))


def test_a_month_without_a_year_is_the_latest_that_has_begun():
    assert period_in("spend in November", date(2026, 3, 15)).from_date == date(2025, 11, 1)
    assert period_in("spend in March", date(2026, 3, 15)).to_date == date(2026, 3, 15)


@pytest.mark.parametrize(
    "question", ["What do we spend?", "How many BRG-2026?", "May we reorder?", "spend in the last 0 days"]
)
def test_no_time_in_the_question(question):
    assert period_in(question, THURSDAY) is None


def test_far_away_times_do_not_break_anything():
    assert period_in("spend in the last 99999999 years", THURSDAY).days > 300_000
    assert period_in("spend in 2027", THURSDAY).from_date == date(2027, 1, 1)


def test_questions_about_the_future():
    for question in ("What will steel cost next year?", "Forecast our spend", "What comes tomorrow?"):
        assert looks_ahead(question)
    assert not looks_ahead("What did we spend last year?")
