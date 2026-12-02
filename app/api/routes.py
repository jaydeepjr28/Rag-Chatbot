"""FastAPI router for document ingestion, listing, and RAG chat."""

import asyncio
import io
import logging
from urllib.parse import urlparse

import cloudinary.uploader
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from pypdf import PdfReader

from app.config import Settings
from app.llm.gemini import GeminiClient
from app.middleware.auth import require_auth
from app.schemas import (
    AddDocumentRequest,
    ChatRequest,
    ChatResponse,
    DocumentSchema,
)
from app.store.store import QdrantStore

logger = logging.getLogger(__name__)

MAX_HISTORY_MESSAGES = 10
RETRIEVAL_TOP_K = 12
RERANK_TOP_N = 4


class ChatHistoryStore:
    """Thread/async-safe in-memory conversation history per user."""

    def __init__(self, max_messages: int = MAX_HISTORY_MESSAGES) -> None:
        self._lock = asyncio.Lock()
        self._history: dict[str, list[BaseMessage]] = {}
        self._max_messages = max_messages

    async def get(self, user_id: str) -> list[BaseMessage]:
        """Return a snapshot of the user's recent conversation messages."""
        async with self._lock:
            return list(self._history.get(user_id, []))

    async def append_exchange(
        self, user_id: str, user_message: str, ai_answer: str
    ) -> None:
        """Append a user/assistant turn and keep only the most recent window."""
        async with self._lock:
            messages = self._history.setdefault(user_id, [])
            messages.append(HumanMessage(content=user_message))
            messages.append(AIMessage(content=ai_answer))
            if len(messages) > self._max_messages:
                self._history[user_id] = messages[-self._max_messages :]


def get_store(request: Request) -> QdrantStore:
    return request.app.state.store


def get_llm(request: Request) -> GeminiClient:
    return request.app.state.llm


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_history_store(request: Request) -> ChatHistoryStore:
    return request.app.state.history


def _extract_text(filename: str, content_bytes: bytes) -> str:
    """Extract plain text from PDF or text file bytes."""
    if filename.lower().endswith(".pdf"):
        reader = PdfReader(io.BytesIO(content_bytes))
        extracted = "".join(page.extract_text() or "" for page in reader.pages)
        return extracted.strip()
    return content_bytes.decode("utf-8", errors="replace").strip()


def _upload_to_cloudinary(
    cloudinary_url: str, content_bytes: bytes, filename: str
) -> str:
    """Upload raw file bytes to Cloudinary if configured, returning secure_url or empty string."""
    parsed = urlparse(cloudinary_url)
    if parsed.scheme != "cloudinary" or not parsed.hostname:
        logger.warning("Invalid CLOUDINARY_URL format; skipping upload")
        return ""

    try:
        response = cloudinary.uploader.upload(
            io.BytesIO(content_bytes),
            folder="rag_chatbot",
            resource_type="auto",
            filename_override=filename or "upload",
            cloud_name=parsed.hostname,
            api_key=parsed.username,
            api_secret=parsed.password,
        )
        return str(response.get("secure_url") or "")
    except Exception as exc:
        logger.warning("Cloudinary upload failed: %s", exc)
        return ""


router = APIRouter(prefix="/api", dependencies=[Depends(require_auth)])


@router.get(
    "/documents",
    response_model=list[DocumentSchema],
    response_model_exclude_none=True,
)
async def get_documents(
    user_id: str = Depends(require_auth),
    store: QdrantStore = Depends(get_store),
) -> list[DocumentSchema]:
    """Return all catalogued documents belonging to the authenticated user."""
    try:
        return await store.documents(user_id)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc


@router.post(
    "/documents",
    status_code=status.HTTP_201_CREATED,
    response_model=DocumentSchema,
    response_model_exclude_none=True,
)
async def add_document(
    payload: AddDocumentRequest,
    user_id: str = Depends(require_auth),
    store: QdrantStore = Depends(get_store),
) -> DocumentSchema:
    """Index pasted text for the authenticated user."""
    text = payload.text.strip()
    if not text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="text is empty",
        )

    source = payload.source.strip() or "pasted-text"

    try:
        return await store.add_document(user_id, source, text, "")
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc


@router.post(
    "/upload",
    status_code=status.HTTP_201_CREATED,
    response_model=DocumentSchema,
    response_model_exclude_none=True,
)
async def upload_document(
    file: UploadFile | None = File(default=None),
    source: str = Form(default=""),
    user_id: str = Depends(require_auth),
    store: QdrantStore = Depends(get_store),
    settings: Settings = Depends(get_settings),
) -> DocumentSchema:
    """Extract text from an uploaded PDF or plain-text file and index it."""
    if file is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="missing file",
        )

    filename = file.filename or "uploaded-file"
    source_name = source.strip() or filename

    try:
        content_bytes = await file.read()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="failed to read file",
        ) from exc
    finally:
        await file.close()

    try:
        text = await asyncio.to_thread(_extract_text, filename, content_bytes)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="failed to read pdf format",
        ) from exc

    if not text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="file is empty or text could not be extracted",
        )

    cloudinary_url = ""
    if settings.cloudinary_url:
        cloudinary_url = await asyncio.to_thread(
            _upload_to_cloudinary,
            settings.cloudinary_url,
            content_bytes,
            filename,
        )

    try:
        return await store.add_document(user_id, source_name, text, cloudinary_url)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc


@router.post("/chat", response_model=ChatResponse)
async def chat(
    payload: ChatRequest,
    user_id: str = Depends(require_auth),
    store: QdrantStore = Depends(get_store),
    llm: GeminiClient = Depends(get_llm),
    settings: Settings = Depends(get_settings),
    history_store: ChatHistoryStore = Depends(get_history_store),
) -> ChatResponse:
    """Retrieve relevant chunks for the user and answer with Gemini."""
    user_message = payload.message.strip()
    if not user_message:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="message is empty",
        )

    try:
        candidates = await store.search(user_id, user_message, max_results=RETRIEVAL_TOP_K)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc

    search_results = await llm.rerank(
        user_message, candidates, top_n=RERANK_TOP_N
    )

    if search_results:
        context_text = "".join(
            f"Source: {result.chunk.source}\n{result.chunk.text}\n\n"
            for result in search_results
        )
    else:
        context_text = "No relevant documents found."

    system_prompt = f"You are a helpful assistant. Use these excerpts to answer:\n{context_text}"
    user_history = await history_store.get(user_id)

    try:
        ai_answer = await asyncio.wait_for(
            llm.complete(system_prompt, user_history, user_message),
            timeout=settings.chat_timeout_seconds,
        )
    except TimeoutError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="LLM request timed out",
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc

    await history_store.append_exchange(user_id, user_message, ai_answer)
    return ChatResponse(answer=ai_answer, sources=search_results)
