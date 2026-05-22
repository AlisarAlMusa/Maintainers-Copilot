from pydantic import BaseModel, Field


class RerankCandidate(BaseModel):
    id: int
    content: str


class RerankRequest(BaseModel):
    query: str = Field(min_length=1)
    candidates: list[RerankCandidate] = Field(min_length=1)


class RankedResult(BaseModel):
    id: int
    score: float


class RerankResponse(BaseModel):
    results: list[RankedResult]
    model_name: str
