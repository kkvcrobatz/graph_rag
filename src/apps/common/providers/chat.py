import json
from dataclasses import dataclass
from urllib import request
from urllib.error import HTTPError

from django.conf import settings


class ChatProviderError(RuntimeError):
    pass


@dataclass
class OpenAICompatibleChatProvider:
    base_url: str
    model: str
    api_key: str = ""
    timeout_seconds: float = 60.0

    def _chat_url(self) -> str:
        base = self.base_url.rstrip("/")
        if base.endswith("/v1"):
            return f"{base}/chat/completions"
        return f"{base}/v1/chat/completions"

    def chat(self, messages: list[dict[str, str]]) -> str:
        if not self.model:
            raise ChatProviderError("LLM_MODEL is required.")

        payload = {"model": self.model, "messages": messages}
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        req = request.Request(
            url=self._chat_url(),
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=self.timeout_seconds) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except HTTPError as exc:
            detail = ""
            try:
                raw = exc.read().decode("utf-8")
                detail = f" response={raw}"
            except Exception:
                detail = ""
            raise ChatProviderError(
                f"Chat request failed: HTTP {exc.code} {exc.reason}.{detail}"
            ) from exc
        except Exception as exc:
            raise ChatProviderError(f"Chat request failed: {exc}") from exc

        choices = body.get("choices") or []
        if not choices:
            raise ChatProviderError("Invalid chat response format: missing choices.")
        content = ((choices[0].get("message") or {}).get("content") or "").strip()
        if not content:
            raise ChatProviderError("Invalid chat response format: empty content.")
        return content


def get_chat_provider() -> OpenAICompatibleChatProvider:
    return OpenAICompatibleChatProvider(
        base_url=settings.LLM_BASE_URL,
        model=settings.LLM_MODEL,
        api_key=settings.LLM_API_KEY,
        timeout_seconds=settings.LLM_TIMEOUT_SECONDS,
    )
