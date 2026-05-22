from pydantic import BaseModel, ConfigDict, Field


class ToolClassifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1)
    body: str = Field(min_length=1)


class ToolClassifyResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str
    confidence: float
    model_name: str


class ToolNerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1)


class ToolEntity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    label: str
    start: int
    end: int


class ToolNerResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    entities: list[ToolEntity]
    model_name: str


class ToolSummaryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1)
    max_sentences: int = Field(default=3, ge=1, le=10)


class ToolSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str
    model_name: str
