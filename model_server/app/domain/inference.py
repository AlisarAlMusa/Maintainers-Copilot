from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

IssueLabel = Literal["bug", "feature", "docs", "question"]


class ClassificationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1)
    body: str = ""


class ClassificationResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: IssueLabel
    confidence: float = Field(ge=0.0, le=1.0)
    model_name: str


class NerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1)


class Entity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    label: str
    start: int
    end: int


class NerResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    entities: list[Entity]
    model_name: str


class SummaryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1)
    max_sentences: int = Field(default=3, ge=1, le=10)


class SummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str
    model_name: str
