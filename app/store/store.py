"""Qdrant vector store integration using LangChain Qdrant and RecursiveCharacterTextSplitter."""

import asyncio
import logging
import uuid

from langchain_core.documents import Document
from langchain_qdrant import QdrantVectorStore
from langchain_text_splitters import RecursiveCharacterTextSplitter
from qdrant_client import QdrantClient, models

from app.llm.gemini import GeminiClient
from app.schemas import ChunkSchema, DocumentSchema, SearchResultSchema

logger = logging.getLogger(__name__)

COLLECTION_NAME = "documents"
CHUNK_SIZE = 1000
CHUNK_OVERLAP = 200


def normalize_qdrant_url(qdrant_url: str) -> str:
    """Ensure QDRANT_URL has an HTTP/HTTPS scheme."""
    url = qdrant_url.strip()
    if not url:
        raise ValueError("QDRANT_URL is required")
    if not url.startswith(("http://", "https://")):
        return f"http://{url}"
    return url


def _user_filter(user_id: str) -> models.Filter:
    """Build a Qdrant payload filter scoped to a user ID."""
    return models.Filter(
        must=[
            models.FieldCondition(
                key="metadata.userId",
                match=models.MatchValue(value=user_id),
            )
        ]
    )


class QdrantStore:
    """Manages document chunking, embedding storage, listing, and similarity search in Qdrant."""

    def __init__(
        self,
        qdrant_url: str,
        qdrant_api_key: str,
        llm_client: GeminiClient,
        collection_name: str = COLLECTION_NAME,
        client: QdrantClient | None = None,
    ) -> None:
        self.llm_client = llm_client
        self.collection_name = collection_name
        self.client = client or QdrantClient(
            url=normalize_qdrant_url(qdrant_url),
            api_key=qdrant_api_key or None,
        )
        self._collection_lock = asyncio.Lock()
        self._collection_ready = False

    def _vector_store(self) -> QdrantVectorStore:
        """Create a LangChain QdrantVectorStore bound to the configured embeddings."""
        if self.llm_client.embeddings is None:
            raise RuntimeError("GEMINI_API_KEY is not set")
        return QdrantVectorStore(
            client=self.client,
            collection_name=self.collection_name,
            embedding=self.llm_client.embeddings,
            validate_embeddings=False,
            validate_collection_config=False,
        )

    async def _ensure_collection(self) -> None:
        """Create the Qdrant collection and userId payload index if they do not exist."""
        if self._collection_ready:
            return

        async with self._collection_lock:
            if self._collection_ready:
                return

            exists = await asyncio.to_thread(
                self.client.collection_exists, self.collection_name
            )
            if not exists:
                probe_vector = await self.llm_client.generate_embedding("dimension check")
                await asyncio.to_thread(
                    self.client.create_collection,
                    collection_name=self.collection_name,
                    vectors_config=models.VectorParams(
                        size=len(probe_vector),
                        distance=models.Distance.COSINE,
                    ),
                )

            try:
                await asyncio.to_thread(
                    self.client.create_payload_index,
                    collection_name=self.collection_name,
                    field_name="metadata.userId",
                    field_schema=models.PayloadSchemaType.KEYWORD,
                )
            except Exception as exc:
                logger.debug("Skipping payload index creation: %s", exc)

            self._collection_ready = True

    async def add_document(
        self,
        user_id: str,
        source: str,
        text: str,
        file_url: str = "",
    ) -> DocumentSchema:
        """Split text into overlapping chunks, embed them, and upsert into Qdrant."""
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=CHUNK_SIZE,
            chunk_overlap=CHUNK_OVERLAP,
        )
        chunks = splitter.split_text(text)
        document_id = str(uuid.uuid4())

        docs = [
            Document(
                page_content=chunk_text,
                metadata={
                    "userId": user_id,
                    "docId": document_id,
                    "source": source,
                    "fileUrl": file_url,
                },
            )
            for chunk_text in chunks
        ]

        if docs:
            await self._ensure_collection()
            await self._vector_store().aadd_documents(docs)

        return DocumentSchema(
            id=document_id,
            source=source,
            file_url=file_url or None,
            chunk_count=len(chunks),
            chars=len(text),
        )

    async def documents(self, user_id: str) -> list[DocumentSchema]:
        """List all catalogued documents belonging to a user by scrolling Qdrant payloads."""
        exists = await asyncio.to_thread(
            self.client.collection_exists, self.collection_name
        )
        if not exists:
            return []

        def _scroll_all() -> list[DocumentSchema]:
            doc_map: dict[str, DocumentSchema] = {}
            next_offset = None
            scroll_filter = _user_filter(user_id)

            while True:
                points, next_offset = self.client.scroll(
                    collection_name=self.collection_name,
                    scroll_filter=scroll_filter,
                    limit=1000,
                    offset=next_offset,
                    with_payload=True,
                    with_vectors=False,
                )
                for point in points:
                    payload = point.payload or {}
                    meta = (
                        payload["metadata"]
                        if isinstance(payload.get("metadata"), dict)
                        else payload
                    )
                    doc_id = str(meta.get("docId") or "")
                    if not doc_id:
                        continue

                    if doc_id not in doc_map:
                        file_url = str(meta.get("fileUrl") or "")
                        doc_map[doc_id] = DocumentSchema(
                            id=doc_id,
                            source=str(meta.get("source") or ""),
                            file_url=file_url or None,
                            chunk_count=0,
                            chars=0,
                        )
                    doc_map[doc_id].chunk_count += 1

                if next_offset is None:
                    break

            return list(doc_map.values())

        return await asyncio.to_thread(_scroll_all)

    async def search(
        self,
        user_id: str,
        query: str,
        max_results: int = 4,
    ) -> list[SearchResultSchema]:
        """Find the top matching document chunks for the user's question."""
        exists = await asyncio.to_thread(
            self.client.collection_exists, self.collection_name
        )
        if not exists:
            return []

        matches = await self._vector_store().asimilarity_search_with_score(
            query,
            k=max_results,
            filter=_user_filter(user_id),
        )

        return [
            SearchResultSchema(
                chunk=ChunkSchema(
                    source=str(doc.metadata.get("source", "")),
                    text=doc.page_content,
                ),
                score=float(score),
            )
            for doc, score in matches
        ]
