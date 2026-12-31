"""A question to the assistant, and its answer."""

from enum import StrEnum

from pydantic import BaseModel, Field

from app.schemas.common import text


class Question(BaseModel):
    question: text(300)


class AnswerStatus(StrEnum):
    ANSWERED = "answered"
    NO_DATA = "no_data"
    NOT_SUPPORTED = "not_supported"
    NOT_ALLOWED = "not_allowed"
    UNCLEAR = "unclear"


class Fact(BaseModel):
    label: str
    value: str


class Column(BaseModel):
    label: str
    is_number: bool = False


class Figures(BaseModel):
    """Written out as people read them."""

    facts: list[Fact]
    columns: list[Column]
    rows: list[list[str]] = Field(description="The first ones, in the order of the page behind them")
    total: int = Field(description="How many rows there are altogether")
    path: str = Field(description="The page that shows all of it")


class Answer(BaseModel):
    status: AnswerStatus
    topic: str | None = Field(None, description="How the question was understood")
    message: str = Field(description="Worked out by IndusIQ, not by the language model")
    filters: list[Fact] = Field([], description="Which records and days the figures cover")
    notes: list[str] = Field([], description="Parts of the question that the figures do not follow")
    figures: Figures | None = None
    explanation: list[str] = Field(
        [], description="Sentences about these figures. The language model chose them, but did not write them."
    )
    is_explained: bool = Field(True, description="False if the language model stopped answering")
    examples: list[str] = Field([], description="Questions that this person can ask instead")


class AssistantInfo(BaseModel):
    is_ready: bool = Field(description="The language model is running")
    model: str
    examples: list[str] = Field(description="One question for each topic that this role may see")
