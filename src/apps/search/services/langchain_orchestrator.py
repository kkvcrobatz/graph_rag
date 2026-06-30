from dataclasses import dataclass
import re

from apps.common.providers.chat import ChatProviderError, get_chat_provider
from langchain_core.prompts import ChatPromptTemplate

from apps.search.retrievers.hybrid import HybridRetriever
from apps.search.services.context_builder import build_context


SYSTEM_PROMPT = """You are a retrieval-augmented assistant.
Answer only from provided evidence.
If evidence is insufficient, say what is missing.
Always keep answers concise and factual.
Do not output hidden reasoning or thinking traces.
Do not include <think>...</think> content."""


@dataclass
class QAOutput:
    answer: str
    context: str


class StubChatModel:
    """Temporary placeholder before wiring real LLM provider."""

    def invoke(self, messages) -> str:
        _ = messages
        return "LLM provider not configured yet. Retrieval pipeline is ready."


class OpenAICompatibleChatModel:
    def __init__(self) -> None:
        self.provider = get_chat_provider()

    @staticmethod
    def _role_map(role: str) -> str:
        if role == "human":
            return "user"
        if role == "ai":
            return "assistant"
        return role

    def invoke(self, messages) -> str:
        api_messages = [
            {"role": self._role_map(m.type), "content": m.content} for m in messages
        ]
        return self.provider.chat(api_messages)


class LangChainQAOrchestrator:
    def __init__(self, retriever: HybridRetriever, chat_model=None) -> None:
        self.retriever = retriever
        if chat_model is not None:
            self.chat_model = chat_model
        else:
            try:
                self.chat_model = OpenAICompatibleChatModel()
            except Exception:
                self.chat_model = StubChatModel()
        self.prompt = ChatPromptTemplate.from_messages(
            [
                ("system", SYSTEM_PROMPT),
                (
                    "human",
                    "User query:\n{query}\n\nRetrieved evidence:\n{context}\n\nProvide final answer.",
                ),
            ]
        )

    def answer(self, query: str, top_k: int = 10) -> QAOutput:
        results = self.retriever.retrieve(query, top_k=top_k)
        context = build_context(results)
        messages = self.prompt.format_messages(query=query, context=context)
        try:
            answer = self.chat_model.invoke(messages)
        except ChatProviderError as exc:
            answer = f"LLM provider error: {exc}"
        answer = self._strip_think_tags(answer)
        return QAOutput(answer=answer, context=context)

    @staticmethod
    def _strip_think_tags(text: str) -> str:
        # Remove model reasoning traces if a provider returns them.
        cleaned = re.sub(r"<think>.*?</think>\s*", "", text, flags=re.DOTALL | re.IGNORECASE)
        return cleaned.strip()
