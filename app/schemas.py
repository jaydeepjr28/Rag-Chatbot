"""Pydantic request and response schemas matching the existing API contract."""

from pydantic import BaseModel, ConfigDict, Field


class DocumentSchema(BaseModel):
    """Represents a document indexed into the vector store."""

    model_config = ConfigDict(populate_by_name=True)

    id: str
    source: str
    file_url: str | None = Field(default=None, alias="fileUrl")
    chunk_count: int = Field(alias="chunkCount")
    chars: int = 0


class AddDocumentRequest(BaseModel):
    """Request body for indexing pasted text."""

    source: str = ""
    text: str = ""


class ChunkSchema(BaseModel):
    """A retrieved chunk of text from a stored document."""

    source: str
    text: str


class SearchResultSchema(BaseModel):
    """Similarity search hit pairing a chunk with its relevance score."""

    chunk: ChunkSchema
    score: float


class ChatRequest(BaseModel):
    """Request body for asking a question against indexed documents."""

    message: str = ""


class ChatResponse(BaseModel):
    """Response body containing the generated answer and retrieved sources."""

    answer: str
    sources: list[SearchResultSchema]
