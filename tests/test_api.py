"""Tests for FastAPI endpoints, JWT authentication, CORS, and RAG chat flow."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage

from app.auth.jwt import create_access_token
from app.auth.users import UserStore
from app.config import Settings
from app.middleware.auth import require_auth
from app.schemas import ChunkSchema, DocumentSchema, SearchResultSchema
from main import create_app


def _build_minimal_pdf(text: str) -> bytes:
    """Create a valid minimal single-page PDF containing the given ASCII text."""
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream_data = f"BT\n/F1 12 Tf\n72 720 Td\n({escaped}) Tj\nET\n".encode("latin1")

    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n",
        f"4 0 obj\n<< /Length {len(stream_data)} >>\nstream\n".encode("latin1")
        + stream_data
        + b"endstream\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]

    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(pdf))
        pdf.extend(obj)

    xref_offset = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin1"))
    pdf.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n \n".encode("latin1"))
    pdf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n".encode(
            "latin1"
        )
    )
    return bytes(pdf)


def _make_test_client(
    *,
    jwt_secret: str = "test-jwt-secret-key-with-sufficient-bytes",
    cloudinary_url: str = "",
    chat_timeout_seconds: float = 55.0,
    bypass_auth_user: str | None = "user_test_1",
) -> tuple[TestClient, MagicMock, MagicMock, UserStore]:
    mock_store = MagicMock()
    mock_store.documents = AsyncMock(return_value=[])
    mock_store.add_document = AsyncMock(
        return_value=DocumentSchema(
            id="doc-1",
            source="notes.txt",
            file_url=None,
            chunk_count=1,
            chars=12,
        )
    )
    mock_store.search = AsyncMock(return_value=[])

    mock_llm = MagicMock()
    mock_llm.complete = AsyncMock(return_value="Here is your answer.")
    mock_llm.rerank = AsyncMock(
        side_effect=lambda _query, candidates, top_n=4: candidates[:top_n]
    )

    user_store = UserStore(":memory:")

    settings = Settings(
        gemini_api_key="test-key",
        jwt_secret=jwt_secret,
        database_path=":memory:",
        qdrant_url="http://localhost:6333",
        cloudinary_url=cloudinary_url,
        chat_timeout_seconds=chat_timeout_seconds,
    )

    app = create_app(
        settings=settings,
        llm_client=mock_llm,
        store=mock_store,
        user_store=user_store,
    )
    if bypass_auth_user is not None:
        app.dependency_overrides[require_auth] = lambda: bypass_auth_user

    client = TestClient(app)
    return client, mock_store, mock_llm, user_store


def test_static_ui_and_cors() -> None:
    client, _, _, user_store = _make_test_client()
    try:
        with client:
            res = client.get("/")
            assert res.status_code == 200
            assert "The Stacks" in res.text
            assert '<div id="root"></div>' in res.text

            favicon_res = client.get("/favicon.svg")
            assert favicon_res.status_code == 200
            assert "<svg" in favicon_res.text

            preflight = client.options(
                "/api/documents",
                headers={
                    "Origin": "http://example.com",
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "Authorization, Content-Type",
                },
            )
            assert preflight.status_code in (200, 204)
            assert preflight.headers.get("access-control-allow-origin") == "*"
    finally:
        user_store.close()


def test_register_login_me_and_jwt_middleware() -> None:
    client, mock_store, _, user_store = _make_test_client(bypass_auth_user=None)
    try:
        with client:
            # Protected route rejects missing or malformed header
            missing = client.get("/api/documents")
            assert missing.status_code == 401
            assert missing.json() == {"error": "Missing Authorization header"}

            bad_format = client.get(
                "/api/documents",
                headers={"Authorization": "Token abc"},
            )
            assert bad_format.status_code == 401
            assert bad_format.json() == {"error": "Invalid Authorization header format"}

            # Register validates inputs and prevents duplicate emails
            short_pw = client.post(
                "/api/auth/register",
                json={"email": "alice@example.com", "password": "short"},
            )
            assert short_pw.status_code == 400
            assert short_pw.json() == {
                "error": "password must be at least 8 characters"
            }

            registered = client.post(
                "/api/auth/register",
                json={"email": "Alice@example.com", "password": "supersecret123"},
            )
            assert registered.status_code == 201
            reg_body = registered.json()
            assert reg_body["user"]["email"] == "alice@example.com"
            user_id = reg_body["user"]["id"]
            token = reg_body["token"]

            dup = client.post(
                "/api/auth/register",
                json={"email": "alice@example.com", "password": "supersecret123"},
            )
            assert dup.status_code == 409
            assert dup.json() == {"error": "email already registered"}

            # Wrong password fails
            bad_login = client.post(
                "/api/auth/login",
                json={"email": "alice@example.com", "password": "wrong"},
            )
            assert bad_login.status_code == 401
            assert bad_login.json() == {"error": "invalid email or password"}

            # Login returns a working token
            logged_in = client.post(
                "/api/auth/login",
                json={"email": "alice@example.com", "password": "supersecret123"},
            )
            assert logged_in.status_code == 200
            assert logged_in.json()["user"] == {
                "id": user_id,
                "email": "alice@example.com",
            }

            # /api/auth/me and /api/documents accept valid JWT
            me_res = client.get(
                "/api/auth/me",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert me_res.status_code == 200
            assert me_res.json() == {"id": user_id, "email": "alice@example.com"}

            docs_res = client.get(
                "/api/documents",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert docs_res.status_code == 200
            mock_store.documents.assert_awaited_once_with(user_id)

            # Expired token fails
            expired_token = create_access_token(
                user_id=user_id,
                email="alice@example.com",
                secret="test-jwt-secret-key-with-sufficient-bytes",
                expires_minutes=-1,
            )
            expired_res = client.get(
                "/api/documents",
                headers={"Authorization": f"Bearer {expired_token}"},
            )
            assert expired_res.status_code == 401
            assert expired_res.json() == {"error": "Invalid token: token expired"}
    finally:
        user_store.close()


def test_get_documents_omits_empty_file_url() -> None:
    client, mock_store, _, user_store = _make_test_client()
    mock_store.documents = AsyncMock(
        return_value=[
            DocumentSchema(id="d1", source="a.txt", file_url=None, chunk_count=2, chars=0),
            DocumentSchema(
                id="d2",
                source="b.pdf",
                file_url="https://cdn.example/b.pdf",
                chunk_count=3,
                chars=0,
            ),
        ]
    )
    try:
        with client:
            res = client.get("/api/documents")
            assert res.status_code == 200
            assert res.json() == [
                {"id": "d1", "source": "a.txt", "chunkCount": 2, "chars": 0},
                {
                    "id": "d2",
                    "source": "b.pdf",
                    "fileUrl": "https://cdn.example/b.pdf",
                    "chunkCount": 3,
                    "chars": 0,
                },
            ]
    finally:
        user_store.close()


def test_add_document_validation_and_defaults() -> None:
    client, mock_store, _, user_store = _make_test_client()
    try:
        with client:
            bad_json = client.post(
                "/api/documents",
                content=b"{not-json",
                headers={"Content-Type": "application/json"},
            )
            assert bad_json.status_code == 400
            assert bad_json.json() == {"error": "invalid json"}

            empty = client.post("/api/documents", json={"source": "x", "text": "   "})
            assert empty.status_code == 400
            assert empty.json() == {"error": "text is empty"}

            mock_store.add_document = AsyncMock(
                return_value=DocumentSchema(
                    id="doc-99",
                    source="pasted-text",
                    file_url=None,
                    chunk_count=1,
                    chars=11,
                )
            )
            created = client.post("/api/documents", json={"text": "hello world"})
            assert created.status_code == 201
            mock_store.add_document.assert_awaited_once_with(
                "user_test_1", "pasted-text", "hello world", ""
            )
            assert created.json() == {
                "id": "doc-99",
                "source": "pasted-text",
                "chunkCount": 1,
                "chars": 11,
            }
    finally:
        user_store.close()


def test_upload_text_pdf_and_cloudinary() -> None:
    client, mock_store, _, user_store = _make_test_client(
        cloudinary_url="cloudinary://key:secret@demo_cloud"
    )
    try:
        with client:
            missing = client.post("/api/upload")
            assert missing.status_code == 400
            assert missing.json() == {"error": "missing file"}

            empty_txt = client.post(
                "/api/upload",
                files={"file": ("empty.txt", b"   \n ", "text/plain")},
            )
            assert empty_txt.status_code == 400
            assert empty_txt.json() == {
                "error": "file is empty or text could not be extracted"
            }

            bad_pdf = client.post(
                "/api/upload",
                files={"file": ("broken.pdf", b"not a real pdf", "application/pdf")},
            )
            assert bad_pdf.status_code == 500
            assert bad_pdf.json() == {"error": "failed to read pdf format"}

            pdf_bytes = _build_minimal_pdf("Quarterly RAG report")
            mock_store.add_document = AsyncMock(
                return_value=DocumentSchema(
                    id="pdf-1",
                    source="custom.pdf",
                    file_url="https://res.cloudinary.com/demo_cloud/raw/upload/custom.pdf",
                    chunk_count=1,
                    chars=20,
                )
            )

            with patch(
                "app.api.routes.cloudinary.uploader.upload",
                return_value={
                    "secure_url": "https://res.cloudinary.com/demo_cloud/raw/upload/custom.pdf"
                },
            ) as mock_upload:
                res = client.post(
                    "/api/upload",
                    files={"file": ("report.pdf", pdf_bytes, "application/pdf")},
                    data={"source": "custom.pdf"},
                )
                assert res.status_code == 201
                mock_upload.assert_called_once()
                mock_store.add_document.assert_awaited_once_with(
                    "user_test_1",
                    "custom.pdf",
                    "Quarterly RAG report",
                    "https://res.cloudinary.com/demo_cloud/raw/upload/custom.pdf",
                )
                assert res.json()["fileUrl"] == (
                    "https://res.cloudinary.com/demo_cloud/raw/upload/custom.pdf"
                )

            with patch(
                "app.api.routes.cloudinary.uploader.upload",
                side_effect=RuntimeError("cloudinary down"),
            ):
                mock_store.add_document.reset_mock()
                res_txt = client.post(
                    "/api/upload",
                    files={"file": ("note.txt", b"Plain text body", "text/plain")},
                )
                assert res_txt.status_code == 201
                mock_store.add_document.assert_awaited_once_with(
                    "user_test_1", "note.txt", "Plain text body", ""
                )
    finally:
        user_store.close()


def test_chat_flow_history_window_and_timeout() -> None:
    client, mock_store, mock_llm, user_store = _make_test_client(
        chat_timeout_seconds=0.05
    )
    try:
        with client:
            empty = client.post("/api/chat", json={"message": "   "})
            assert empty.status_code == 400
            assert empty.json() == {"error": "message is empty"}

            mock_store.search = AsyncMock(
                return_value=[
                    SearchResultSchema(
                        chunk=ChunkSchema(
                            source="bio.txt", text="Mitochondria produces ATP."
                        ),
                        score=0.92,
                    )
                ]
            )

            for i in range(6):
                mock_llm.complete = AsyncMock(return_value=f"Answer {i}")
                res = client.post("/api/chat", json={"message": f"Question {i}"})
                assert res.status_code == 200
                data = res.json()
                assert data["answer"] == f"Answer {i}"
                assert data["sources"] == [
                    {
                        "chunk": {
                            "source": "bio.txt",
                            "text": "Mitochondria produces ATP.",
                        },
                        "score": 0.92,
                    }
                ]
                system_prompt, passed_history, user_msg = mock_llm.complete.call_args.args
                assert "Source: bio.txt\nMitochondria produces ATP." in system_prompt
                assert user_msg == f"Question {i}"
                assert len(passed_history) == min(i * 2, 10)
                if i == 5:
                    assert passed_history[0] == HumanMessage(content="Question 0")
                    assert passed_history[-1] == AIMessage(content="Answer 4")

            mock_llm.complete = AsyncMock(return_value="Answer 6")
            res_7 = client.post("/api/chat", json={"message": "Question 6"})
            assert res_7.status_code == 200
            passed_history = mock_llm.complete.call_args.args[1]
            assert len(passed_history) == 10
            assert passed_history[0] == HumanMessage(content="Question 1")

            mock_store.search = AsyncMock(return_value=[])
            res_empty = client.post("/api/chat", json={"message": "No docs?"})
            assert res_empty.status_code == 200
            assert "No relevant documents found." in mock_llm.complete.call_args.args[0]

            # Two-stage retrieval: fetches 12 candidates and prompts with reranked top 4
            candidates = [
                SearchResultSchema(
                    chunk=ChunkSchema(source=f"doc-{idx}.txt", text=f"Passage {idx}"),
                    score=0.9 - idx * 0.05,
                )
                for idx in range(6)
            ]
            reranked_top = [
                SearchResultSchema(
                    chunk=ChunkSchema(source="doc-5.txt", text="Passage 5"),
                    score=0.99,
                ),
                SearchResultSchema(
                    chunk=ChunkSchema(source="doc-3.txt", text="Passage 3"),
                    score=0.81,
                ),
            ]
            mock_store.search = AsyncMock(return_value=candidates)
            mock_llm.rerank = AsyncMock(return_value=reranked_top)
            mock_llm.complete = AsyncMock(return_value="Reranked answer")

            rerank_res = client.post("/api/chat", json={"message": "Specific fact?"})
            assert rerank_res.status_code == 200
            mock_store.search.assert_awaited_once_with(
                "user_test_1", "Specific fact?", max_results=12
            )
            mock_llm.rerank.assert_awaited_once_with(
                "Specific fact?", candidates, top_n=4
            )
            prompt_sent = mock_llm.complete.call_args.args[0]
            assert "Source: doc-5.txt\nPassage 5" in prompt_sent
            assert "Source: doc-0.txt" not in prompt_sent
            assert rerank_res.json() == {
                "answer": "Reranked answer",
                "sources": [
                    {"chunk": {"source": "doc-5.txt", "text": "Passage 5"}, "score": 0.99},
                    {"chunk": {"source": "doc-3.txt", "text": "Passage 3"}, "score": 0.81},
                ],
            }

            async def slow_complete(*_args):
                await asyncio.sleep(0.2)
                return "too late"

            mock_llm.complete = slow_complete
            timeout_res = client.post("/api/chat", json={"message": "Slow?"})
            assert timeout_res.status_code == 502
            assert timeout_res.json() == {"error": "LLM request timed out"}

            bad_chat_json = client.post(
                "/api/chat",
                content=b"{bad",
                headers={"Content-Type": "application/json"},
            )
            assert bad_chat_json.status_code == 400
            assert bad_chat_json.json() == {"error": "invalid json"}
    finally:
        user_store.close()


def test_app_lifespan_initializes_default_dependencies() -> None:
    settings = Settings(
        gemini_api_key="",
        jwt_secret="",
        database_path=":memory:",
        qdrant_url="http://localhost:6333",
    )
    with patch("main.QdrantStore") as mock_qdrant_store:
        app = create_app(settings=settings)
        with TestClient(app) as client:
            assert app.state.settings.jwt_secret
            assert app.state.llm is not None
            assert app.state.users is not None
            assert app.state.store is mock_qdrant_store.return_value
            res = client.get("/")
            assert res.status_code == 200
        mock_qdrant_store.assert_called_once()
