import json

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from apps.search.retrievers.bm25 import BM25Retriever
from apps.search.retrievers.graph import GraphRetriever
from apps.search.retrievers.hybrid import HybridRetriever
from apps.search.retrievers.image import ImageRetriever
from apps.search.retrievers.vector import VectorRetriever
from apps.common.providers.embedding import (
    EmbeddingProviderError,
    get_embedding_provider,
)
from apps.search.services.langchain_orchestrator import LangChainQAOrchestrator


@require_http_methods(["POST"])
@csrf_exempt
def query(request):
    payload = json.loads(request.body or "{}")
    query_text = (payload.get("query") or "").strip()
    top_k = int(payload.get("top_k", 10))
    if not query_text:
        return JsonResponse({"error": "query is required"}, status=400)

    retriever = HybridRetriever(
        retrievers=[BM25Retriever(), VectorRetriever(), GraphRetriever(), ImageRetriever()]
    )
    orchestrator = LangChainQAOrchestrator(retriever=retriever)
    qa = orchestrator.answer(query_text, top_k=top_k)
    results = retriever.retrieve(query_text, top_k=top_k)

    return JsonResponse(
        {
            "query": query_text,
            "top_k": top_k,
            "results": [
                {
                    "source_id": item.source_id,
                    "source_type": item.source_type,
                    "score": item.score,
                    "content": item.content,
                    "metadata": item.metadata,
                }
                for item in results
            ],
            "context": qa.context,
            "answer": qa.answer,
        }
    )


@require_http_methods(["POST"])
@csrf_exempt
def embed_debug(request):
    payload = json.loads(request.body or "{}")
    text = (payload.get("text") or "").strip()
    if not text:
        return JsonResponse({"error": "text is required"}, status=400)

    try:
        vector = get_embedding_provider().embed(text)
    except EmbeddingProviderError as exc:
        return JsonResponse({"error": str(exc)}, status=502)

    return JsonResponse(
        {
            "text": text,
            "embedding_dim": len(vector),
            "embedding_preview": vector[:8],
        }
    )
