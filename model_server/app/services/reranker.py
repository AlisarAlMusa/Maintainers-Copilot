import asyncio
import math
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sentence_transformers import CrossEncoder

from app.domain.rerank import RankedResult, RerankRequest, RerankResponse

MODEL_NAME = "cross-encoder/ms-marco-MiniLM-L-6-v2"


class RerankerService:
    """Cross-encoder reranker using ms-marco-MiniLM-L-6-v2.

    Loaded once at lifespan. Inference runs in asyncio.to_thread to avoid
    blocking the event loop — CPU inference takes ~80ms for 20 pairs.

    Decision: L-6 over L-12 — same MS MARCO training, ~2x faster (80ms vs
    150ms on 20 pairs), marginal quality difference on technical Q→passage
    ranking. See DECISIONS.md D5.
    """

    def __init__(self) -> None:
        from sentence_transformers import CrossEncoder  # deferred import

        self._model: CrossEncoder = CrossEncoder(MODEL_NAME)

    def _score_pairs(self, query: str, texts: list[str]) -> list[float]:
        pairs = [[query, t] for t in texts]
        raw: list[float] = self._model.predict(pairs).tolist()
        # MS MARCO cross-encoders return unbounded logits; sigmoid maps to (0, 1)
        return [1.0 / (1.0 + math.exp(-s)) for s in raw]

    async def rerank(self, request: RerankRequest) -> RerankResponse:
        texts = [c.content for c in request.candidates]
        scores: list[float] = await asyncio.to_thread(
            self._score_pairs, request.query, texts
        )
        results = sorted(
            [
                RankedResult(id=cand.id, score=score)
                for cand, score in zip(request.candidates, scores, strict=True)
            ],
            key=lambda r: r.score,
            reverse=True,
        )
        return RerankResponse(results=results, model_name=MODEL_NAME)
