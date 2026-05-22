from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field

SourceType = Literal["docs", "resolved_issue"]
ChunkType = Literal["issue_body", "maintainer_answer", "resolution", "doc_section"]


class RagPipeline(str, Enum):
    NAIVE = "naive"                              # dense-only, no rewrite, no rerank
    HYBRID = "hybrid"                            # dense+sparse, no rewrite, no rerank
    HYBRID_REWRITE = "hybrid_rewrite"            # dense+sparse, rewrite, no rerank
    HYBRID_REWRITE_RERANK = "hybrid_rewrite_rerank"  # full pipeline (default)


class ChunkMetadata(BaseModel):
    repo: str = ""
    source_type: SourceType = "resolved_issue"
    source_url: str = ""
    chunk_type: ChunkType = "issue_body"
    issue_number: int | None = None
    label: str | None = None
    canonical_label: str | None = None  # bug | feature | docs | question
    author_association: str | None = None
    section_title: str | None = None


class RetrievedChunk(BaseModel):
    id: int
    document_id: int
    chunk_type: ChunkType
    content: str
    metadata: ChunkMetadata
    dense_score: float = 0.0
    sparse_score: float = 0.0
    fused_score: float = 0.0
    rerank_score: float | None = None


class RetrievalFilters(BaseModel):
    repo: str | None = None
    source_type: SourceType | None = None
    chunk_type: ChunkType | None = None
    label: str | None = None                  # raw GitHub label e.g. "Bug", "Regression"
    canonical_label: str | None = None        # applied to ALL chunks (issues + docs)
    issue_canonical_label: str | None = None  # applied to resolved_issue chunks only; docs always pass


class RagQueryRequest(BaseModel):
    query: str = Field(min_length=1)
    filters: RetrievalFilters = Field(default_factory=RetrievalFilters)
    ner_entities: list[str] = Field(default_factory=list)
    conversation_context: list[str] = Field(default_factory=list)
    top_k: int = Field(default=5, ge=1, le=20)
    pipeline: RagPipeline = RagPipeline.HYBRID_REWRITE_RERANK


class RetrievedDocument(BaseModel):
    """All chunks for one document grouped into named fields."""
    document_id: int
    source_url: str
    source_type: str = "resolved_issue"     # "resolved_issue" | "docs"
    canonical_label: str | None = None
    rank: int                               # rank of the matched chunk (1 = best)
    rerank_score: float | None = None
    fused_score: float = 0.0
    # resolved_issue fields
    issue_body: str | None = None
    maintainer_answer: str | None = None
    resolution: str | None = None
    # docs field
    doc_content: str | None = None


class RagQueryResponse(BaseModel):
    documents: list[RetrievedDocument]
    rewritten_query: str | None = None
    original_query: str
    pipeline: RagPipeline = RagPipeline.HYBRID_REWRITE_RERANK
    latency_ms: dict[str, float] = Field(default_factory=dict)


class DocumentRecord(BaseModel):
    id: int
    source_type: SourceType
    source_url: str
    repo: str
    title: str
    metadata: dict = Field(default_factory=dict)


class ChunkRecord(BaseModel):
    document_id: int
    chunk_type: ChunkType
    content: str
    embedding: list[float]
    metadata: dict = Field(default_factory=dict)
