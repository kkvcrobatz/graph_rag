import json
from dataclasses import dataclass
from urllib import request

from django.conf import settings


class EmbeddingProviderError(RuntimeError):
    pass


@dataclass
class OpenAICompatibleEmbeddingProvider:
    base_url: str
    model: str = ""
    api_key: str = ""
    timeout_seconds: float = 30.0

    def _embedding_url(self) -> str:
        base = self.base_url.rstrip("/")
        if base.endswith("/v1"):
            return f"{base}/embeddings"
        return f"{base}/v1/embeddings"

    def embed(self, text: str) -> list[float]:
        payload = {"input": text}
        if self.model:
            payload["model"] = self.model
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        req = request.Request(
            url=self._embedding_url(),
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=self.timeout_seconds) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            raise EmbeddingProviderError(f"Embedding request failed: {exc}") from exc

        data = body.get("data") or []
        if not data or "embedding" not in data[0]:
            raise EmbeddingProviderError("Invalid embedding response format.")
        return data[0]["embedding"]


def get_embedding_base_url() -> str:
    target = settings.EMBEDDING_TARGET
    if target == "windows_local":
        return settings.EMBEDDING_BASE_URL_WINDOWS
    if target == "docker_ubuntu":
        return settings.EMBEDDING_BASE_URL_DOCKER
    raise EmbeddingProviderError(
        f"Unsupported EMBEDDING_TARGET='{target}'. Use 'windows_local' or 'docker_ubuntu'."
    )


def get_embedding_provider() -> OpenAICompatibleEmbeddingProvider:
    return OpenAICompatibleEmbeddingProvider(
        base_url=get_embedding_base_url(),
        model=settings.EMBEDDING_MODEL,
        api_key=settings.EMBEDDING_API_KEY,
        timeout_seconds=settings.EMBEDDING_TIMEOUT_SECONDS,
    )
