from django.conf import settings

from apps.search.services.fusion import (
    apply_section_title_boost,
    dedupe_by_chunk_id,
    reciprocal_rank_fusion,
)

from .base import BaseRetriever
from .types import RetrievalResult


class HybridRetriever(BaseRetriever):
    def __init__(self, retrievers: list[BaseRetriever]) -> None:
        self.retrievers = retrievers

    def retrieve(self, query: str, top_k: int = 10) -> list[RetrievalResult]:
        result_lists = [retriever.retrieve(query, top_k=top_k) for retriever in self.retrievers]
        fused = reciprocal_rank_fusion(result_lists, k=settings.HYBRID_RRF_K)
        fused = apply_section_title_boost(
            fused,
            query=query,
            boost=settings.HYBRID_SECTION_TITLE_BOOST,
        )
        fused = dedupe_by_chunk_id(fused)
        return fused[:top_k]
