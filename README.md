# The Stacks — RAG Chatbot

A small, full-stack Retrieval-Augmented Generation (RAG) chatbot written in Python with **FastAPI** and **LangChain**. Sign in, add pasted text or upload a text/PDF file, then ask Gemini questions grounded in the documents stored for your account.

> This project is intentionally compact and approachable: the API, retrieval flow, authentication dependency, and static UI all live in one repository.

## What it does

- Authenticates users with Clerk JWT verification (`clerk-backend-api`).
- Accepts pasted text, `.txt` files, and text-extractable PDFs (`pypdf`).
- Splits documents into overlapping chunks (1,000 characters with a 200-character overlap) using `RecursiveCharacterTextSplitter`.
- Creates embeddings with Google Gemini (`langchain-google-genai`) and stores them in Qdrant (`langchain-qdrant` / `qdrant-client`).
- Lists catalogued documents per user via Qdrant payload scrolling.
- Retrieves the four closest chunks for each question, scoped to the signed-in user.
- Uses the retrieved chunks and the per-user in-memory conversation history (up to the last 10 messages / 5 exchanges) to generate an answer with Gemini.
- Optionally uploads the original file to Cloudinary and returns its secure URL with the document metadata.

## Architecture

```text
Browser + Clerk
      |
      v
FastAPI ──► Clerk JWT verification
  |                |
  |                v
  |          user ID for request isolation
  |
  ├──► Gemini (LangChain): embeddings + answers
  ├──► Qdrant (LangChain + qdrant-client): document chunks, listing & similarity search
  └──► Cloudinary: optional original-file upload
```

## Prerequisites

- [Python](https://www.python.org/downloads/) **3.12 or newer**
- [uv](https://docs.astral.sh/uv/) for dependency and virtual environment management
- A [Google AI Studio](https://aistudio.google.com/) API key for Gemini
- A [Qdrant](https://cloud.qdrant.io/) instance (Cloud or local)
- A [Clerk](https://clerk.com/) application
- Optional: a [Cloudinary](https://cloudinary.com/) account for retaining uploaded source files

## Configuration

Create a `.env` file in the repository root. It is ignored by Git.

```env
# Required
GEMINI_API_KEY=your_google_ai_studio_key
QDRANT_URL=https://your-cluster.example.qdrant.io
QDRANT_API_KEY=your_qdrant_api_key
CLERK_SECRET_KEY=your_clerk_secret_key

# Optional
GEMINI_MODEL=gemini-2.0-flash
GEMINI_EMBEDDING_MODEL=text-embedding-004
PORT=8080
CLOUDINARY_URL=cloudinary://api_key:api_secret@cloud_name
```

`QDRANT_URL` may be supplied with or without an `http://`/`https://` prefix. For a local Qdrant REST instance, use `http://localhost:6333` (or `localhost:6333`).

### Configure Clerk in the frontend

The React UI lives in `frontend/` and reads `VITE_CLERK_PUBLISHABLE_KEY` from `frontend/.env` (see [`frontend/.env.example`](frontend/.env.example)):

```env
VITE_CLERK_PUBLISHABLE_KEY=pk_test_...
```

The backend uses `CLERK_SECRET_KEY` to verify the bearer token on every `/api/*` request.

## Run locally

Install backend and frontend dependencies, then build the React app:

```bash
uv sync
cd frontend && npm install && npm run build && cd ..
```

Start the FastAPI server (serves the built React app from `frontend/dist/` at `http://localhost:8080`):

```bash
uv run python main.py
```

For frontend development with hot reload, run FastAPI in one terminal and Vite in another (Vite proxies `/api/*` to `http://localhost:8080`):

```bash
# Terminal 1
uv run uvicorn main:app --host 0.0.0.0 --port 8080 --reload

# Terminal 2
cd frontend && npm run dev
```

Open [http://localhost:5173](http://localhost:5173) during Vite development or [http://localhost:8080](http://localhost:8080) when serving the built bundle from FastAPI. To use another backend port with `main.py`, set `PORT` in `.env`.

## API

All API endpoints require an `Authorization: Bearer <Clerk session token>` header.

| Method | Endpoint | Body | Description |
| --- | --- | --- | --- |
| `GET` | `/api/documents` | — | List the current user’s catalogued documents and chunk counts. |
| `POST` | `/api/documents` | JSON: `{"source":"notes.txt","text":"..."}` | Index pasted text. `source` defaults to `pasted-text`. |
| `POST` | `/api/upload` | Multipart form: `file`, optional `source` | Extract and index a PDF or plain-text file. |
| `POST` | `/api/chat` | JSON: `{"message":"What does the document say?"}` | Retrieve up to four relevant chunks and answer the question. |

Example request:

```bash
curl -X POST http://localhost:8080/api/documents \
  -H "Authorization: Bearer $CLERK_SESSION_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"source":"welcome.txt","text":"RAG combines retrieval with generation."}'
```

## RAG flow

1. A user submits text or a file.
2. The server extracts text, then splits it into overlapping chunks.
3. Gemini generates embeddings and Qdrant stores those chunks with the user ID and source metadata.
4. On chat, the question is searched against only that user’s chunks.
5. The top four results are included as context for Gemini’s answer, along with the user’s in-memory chat history.

## Project layout

```text
.
├── main.py                        # FastAPI app wiring, CORS, exception handlers, static routes
├── pyproject.toml                 # Project metadata and uv dependencies
├── uv.lock                        # Locked dependency tree
├── app/
│   ├── config.py                  # Settings and .env loader
│   ├── schemas.py                 # Pydantic request/response models
│   ├── api/
│   │   └── routes.py              # Document, upload, and chat route handlers
│   ├── llm/
│   │   └── gemini.py              # LangChain Google Gemini chat & embedding client
│   ├── middleware/
│   │   └── auth.py                # Clerk Bearer JWT verification dependency
│   └── store/
│       └── store.py               # Qdrant vector store, chunking, listing, and search
├── tests/                         # Pytest unit and integration tests
├── frontend/                      # Minimalist React + Vite frontend
│   ├── src/
│   │   ├── api/client.js          # Authenticated fetch wrapper for /api/*
│   │   ├── components/            # DocumentPanel and ChatPanel components
│   │   ├── App.jsx                # Clerk auth shell and workspace layout
│   │   ├── main.jsx               # ClerkProvider entrypoint
│   │   └── styles.css             # Minimalist light theme styles
│   └── vite.config.js             # Vite dev proxy and Vitest configuration
└── web/static/index.html          # Legacy fallback static HTML page
```

## Testing

Backend tests:

```bash
uv run pytest -v
```

Frontend tests:

```bash
cd frontend && npm test
```

The test suite uses an in-memory Qdrant client and deterministic/mocked dependencies so all unit tests run offline without external credentials.

## Current limitations

- Chat history is held in process memory; it is lost when the server restarts and is not shared across multiple workers/instances.
- Uploaded files are read fully into memory. Add file-size limits before exposing the app publicly.
- Non-PDF uploads are treated as plain text. Scanned PDFs or unsupported formats may not produce extractable text.
- The Qdrant collection is named `documents`; use a separate cluster or collection strategy for environments that must be isolated.

## Security notes

Keep `.env`, Clerk secret keys, Gemini keys, Qdrant API keys, and Cloudinary credentials out of source control. Before deploying, configure Clerk’s allowed origins, serve the app over HTTPS, restrict CORS to known origins, and enforce upload size/type limits.
