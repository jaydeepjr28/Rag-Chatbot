"""Google Gemini LLM and embedding client using LangChain."""

import logging

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings

from app.llm.reranker import DEFAULT_RERANK_TIMEOUT_SECONDS, rerank_candidates
from app.schemas import SearchResultSchema

logger = logging.getLogger(__name__)


class GeminiClient:
    """Wrapper around LangChain's Google Gemini chat and embedding models."""

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-2.0-flash",
        embedding_model: str = "text-embedding-004",
        timeout: float = 55.0,
    ) -> None:
        self.model_name = model or "gemini-2.0-flash"
        self.embedding_model_name = embedding_model or "text-embedding-004"
        self.timeout = timeout

        if not api_key:
            logger.warning(
                "WARNING: GEMINI_API_KEY is not set. You won't be able to chat with the AI!"
            )
            self.chat_model: ChatGoogleGenerativeAI | None = None
            self.rerank_model: ChatGoogleGenerativeAI | None = None
            self.embeddings: GoogleGenerativeAIEmbeddings | None = None
            return

        self.chat_model = ChatGoogleGenerativeAI(
            model=self.model_name,
            google_api_key=api_key,
            timeout=timeout,
        )
        self.rerank_model = ChatGoogleGenerativeAI(
            model=self.model_name,
            google_api_key=api_key,
            timeout=min(timeout, DEFAULT_RERANK_TIMEOUT_SECONDS),
            temperature=0.0,
        )
        self.embeddings = GoogleGenerativeAIEmbeddings(
            model=self.embedding_model_name,
            google_api_key=api_key,
        )

    async def complete(
        self,
        system_prompt: str,
        history: list[BaseMessage],
        user_prompt: str,
    ) -> str:
        """Send system prompt, conversation history, and user message to Gemini."""
        if self.chat_model is None:
            raise RuntimeError("GEMINI_API_KEY is not set")

        messages: list[BaseMessage] = []
        if system_prompt:
            messages.append(SystemMessage(content=system_prompt))
        messages.extend(history)
        messages.append(HumanMessage(content=user_prompt))

        response = await self.chat_model.ainvoke(messages)
        if isinstance(response, AIMessage):
            return str(response.text)
        return str(getattr(response, "content", response))

    async def generate_embedding(self, text: str) -> list[float]:
        """Generate a vector embedding for a single query string."""
        if self.embeddings is None:
            raise RuntimeError("GEMINI_API_KEY is not set")

        return await self.embeddings.aembed_query(text)

    async def rerank(
        self,
        query: str,
        candidates: list[SearchResultSchema],
        top_n: int = 4,
    ) -> list[SearchResultSchema]:
        """Rerank retrieved chunks by relevance using Gemini."""
        model = self.rerank_model if self.rerank_model is not None else self.chat_model
        return await rerank_candidates(
            model,
            query,
            candidates,
            top_n=top_n,
            timeout=min(self.timeout, DEFAULT_RERANK_TIMEOUT_SECONDS),
        )
