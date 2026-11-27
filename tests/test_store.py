"""Tests for QdrantStore chunking, vector search, user isolation, and listing."""

import math
from langchain_core.embeddings import Embeddings
import pytest
from qdrant_client import QdrantClient

from app.llm.gemini import GeminiClient
from app.store.store import QdrantStore, normalize_qdrant_url


class KeywordTestEmbeddings(Embeddings):
    """Deterministic local embeddings that map domain keywords to orthogonal axes."""

    DIMENSIONS = 8

    def _embed(self, text: str) -> list[float]:
        lowered = text.lower()
        vec = [
            float(sum(word in lowered for word in ("mitochondria", "cell", "atp", "powerhouse"))),
            float(sum(word in lowered for word in ("omelette", "egg", "salt", "whisk"))),
            float(sum(word in lowered for word in ("moon", "earth", "orbit", "space"))),
            float(sum(word in lowered for word in ("password", "secret", "banana"))),
            float(sum(word in lowered for word in ("paragraph", "chunking", "testing"))),
            0.1,
            0.05,
            0.02,
        ]
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


def make_test_store() -> QdrantStore:
    llm = GeminiClient(api_key="")
    llm.embeddings = KeywordTestEmbeddings()  # type: ignore[assignment]
    return QdrantStore(
        qdrant_url="http://localhost:6333",
        qdrant_api_key="",
        llm_client=llm,
        client=QdrantClient(":memory:"),
    )


def test_normalize_qdrant_url() -> None:
    assert normalize_qdrant_url("localhost:6333") == "http://localhost:6333"
    assert normalize_qdrant_url("http://localhost:6333") == "http://localhost:6333"
    assert normalize_qdrant_url("https://cluster.qdrant.io") == "https://cluster.qdrant.io"
    with pytest.raises(ValueError, match="QDRANT_URL is required"):
        normalize_qdrant_url("   ")


async def test_search_ranks_relevant_chunk_first() -> None:
    store = make_test_store()
    user_id = "test-user-1"

    await store.add_document(
        user_id,
        "bio.txt",
        "The mitochondria is the powerhouse of the cell and produces ATP.",
    )
    await store.add_document(
        user_id,
        "cooking.txt",
        "To make a good omelette, whisk the eggs and add a pinch of salt.",
    )
    await store.add_document(
        user_id,
        "space.txt",
        "The moon orbits the earth roughly every twenty seven days.",
    )

    results = await store.search(user_id, "what does the mitochondria produce", max_results=3)
    assert len(results) > 0
    assert results[0].chunk.source == "bio.txt"
    assert results[0].score > 0


async def test_search_empty_store_returns_empty_list() -> None:
    store = make_test_store()
    results = await store.search("test-user-1", "anything", max_results=3)
    assert results == []


async def test_add_document_chunks_long_text_and_lists_documents() -> None:
    store = make_test_store()
    user_id = "test-user-1"
    long_text = (
        "This is a fairly long paragraph about testing chunking behavior in the store package.\n\n"
        * 50
    )

    doc = await store.add_document(user_id, "long.txt", long_text)
    assert doc.chunk_count >= 2
    assert doc.chars == len(long_text)
    assert doc.file_url is None

    listed = await store.documents(user_id)
    assert len(listed) == 1
    assert listed[0].id == doc.id
    assert listed[0].source == "long.txt"
    assert listed[0].chunk_count == doc.chunk_count


async def test_store_isolation_between_users() -> None:
    store = make_test_store()
    await store.add_document(
        "user-1",
        "u1.txt",
        "Only user 1 knows the secret password is banana",
        file_url="https://res.cloudinary.com/demo/raw/upload/u1.txt",
    )

    results = await store.search("user-2", "password", max_results=3)
    assert results == []
    assert await store.documents("user-2") == []

    u1_docs = await store.documents("user-1")
    assert len(u1_docs) == 1
    assert u1_docs[0].file_url == "https://res.cloudinary.com/demo/raw/upload/u1.txt"
