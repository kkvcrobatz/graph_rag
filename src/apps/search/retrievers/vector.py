import json
import math

from apps.common.providers.embedding import EmbeddingProviderError, get_embedding_provider
from apps.documents.models import Chunk

from .base import BaseRetriever
from .types import RetrievalResult


class VectorRetriever(BaseRetriever):
    @staticmethod
    def _dot(a: list[float], b: list[float]) -> float:
        return sum(x * y for x, y in zip(a, b))

    @staticmethod
    def _norm(a: list[float]) -> float:
        return math.sqrt(sum(x * x for x in a))

    @classmethod
    def _cosine_similarity(cls, a: list[float], b: list[float]) -> float:
        if not a or not b:
            return 0.0
        denom = cls._norm(a) * cls._norm(b)
        if denom == 0:
            return 0.0
        return cls._dot(a, b) / denom

    def retrieve(self, query: str, top_k: int = 10) -> list[RetrievalResult]:
        try:
            query_vec = get_embedding_provider().embed(query)
        except EmbeddingProviderError:
            return []

        candidates = Chunk.objects.exclude(embedding="").values(
            "id", "document_id", "content", "source_type", "section_title", "embedding"
        )
        scored: list[RetrievalResult] = []
        for item in candidates:
            try:
                chunk_vec = json.loads(item["embedding"])
            except Exception:
                continue
            if not isinstance(chunk_vec, list):
                continue

            score = self._cosine_similarity(query_vec, chunk_vec)
            if score <= 0:
                continue

            scored.append(
                RetrievalResult(
                    source_id=f"chunk:{item['id']}",
                    source_type="vector",
                    score=score,
                    content=item["content"],
                    metadata={
                        "chunk_id": item["id"],
                        "document_id": item["document_id"],
                        "source_type": item["source_type"],
                        "section_title": item["section_title"] or "",
                    },
                )
            )

        scored.sort(key=lambda x: x.score, reverse=True)
        return scored[:top_k]
