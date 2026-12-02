"""Pydantic request and response schemas matching the API contract."""

from pydantic import BaseModel, ConfigDict, Field


class RegisterRequest(BaseModel):
    """Request body for creating a new user account."""

    email: str = ""
    password: str = ""


class LoginRequest(BaseModel):
    """Request body for signing in with email and password."""

    email: str = ""
    password: str = ""


class UserSchema(BaseModel):
    """Public user profile returned by authentication endpoints."""

    id: str
    email: str


class AuthResponse(BaseModel):
    """JWT token and user profile returned on login or registration."""

    token: str
    user: UserSchema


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
