from .base import BaseRetriever
from .types import RetrievalResult


class ImageRetriever(BaseRetriever):
    def retrieve(self, query: str, top_k: int = 10) -> list[RetrievalResult]:
        # TODO: integrate image-caption/image-vector retrieval.
        _ = query
        _ = top_k
        return []

