"""Google Gemini LLM and embedding client using LangChain."""

import logging

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings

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
            self.embeddings: GoogleGenerativeAIEmbeddings | None = None
            return

        self.chat_model = ChatGoogleGenerativeAI(
            model=self.model_name,
            google_api_key=api_key,
            timeout=timeout,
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
