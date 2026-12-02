# The Stacks — RAG Chatbot

A small, full-stack Retrieval-Augmented Generation (RAG) chatbot powered by **FastAPI**, **LangChain**, and a minimalist **React + Vite** frontend. Create an account, sign in with JWT authentication, add pasted text or upload a text/PDF file, then ask Gemini questions grounded in the documents stored for your account.

> This project is intentionally compact and approachable: the API, JWT authentication, retrieval flow, and React frontend all live in one repository.

## What it does

- Authenticates users with email/password accounts persisted in SQLite (`scrypt` password hashing) and signed HS256 JWT tokens (`PyJWT`).
- Accepts pasted text, `.txt` files, and text-extractable PDFs (`pypdf`).
- Splits documents into overlapping chunks (1,000 characters with a 200-character overlap) using `RecursiveCharacterTextSplitter`.
- Creates embeddings with Google Gemini (`langchain-google-genai`) and stores them in Qdrant (`langchain-qdrant` / `qdrant-client`).
- Lists catalogued documents per user via Qdrant payload scrolling.
- Retrieves up to 12 candidate chunks scoped to the signed-in user and reranks them with Gemini structured scoring down to the top 4 passages.
- Uses the reranked chunks and the per-user in-memory conversation history (up to the last 10 messages / 5 exchanges) to generate an answer with Gemini.
- Optionally uploads the original file to Cloudinary and returns its secure URL with the document metadata.

## Architecture

```text
React + Vite UI
      |
      v
FastAPI ──► JWT auth + SQLite user store (/api/auth/*)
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
- [uv](https://docs.astral.sh/uv/) for Python dependency and environment management
- [Node.js](https://nodejs.org/) **20 or newer** for building/running the React frontend
- A [Google AI Studio](https://aistudio.google.com/) API key for Gemini
- A [Qdrant](https://cloud.qdrant.io/) instance (Cloud or local)
- Optional: a [Cloudinary](https://cloudinary.com/) account for retaining uploaded source files

## Configuration

Create a `.env` file in the repository root. It is ignored by Git.

```env
# Required
GEMINI_API_KEY=your_google_ai_studio_key
QDRANT_URL=https://your-cluster.example.qdrant.io
QDRANT_API_KEY=your_qdrant_api_key
JWT_SECRET=replace_with_a_long_random_secret

# Optional
GEMINI_MODEL=gemini-2.0-flash
GEMINI_EMBEDDING_MODEL=text-embedding-004
JWT_EXPIRE_MINUTES=1440
DATABASE_PATH=data/users.db
PORT=8080
CLOUDINARY_URL=cloudinary://api_key:api_secret@cloud_name
```

`QDRANT_URL` may be supplied with or without an `http://`/`https://` prefix. For a local Qdrant REST instance, use `http://localhost:6333` (or `localhost:6333`). If `JWT_SECRET` is omitted, an ephemeral secret is generated per process (tokens reset on restart).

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

### Authentication endpoints

| Method | Endpoint | Body | Description |
| --- | --- | --- | --- |
| `POST` | `/api/auth/register` | JSON: `{"email":"...","password":"..."}` | Register a new user (min 8-char password) and return `{token, user}`. |
| `POST` | `/api/auth/login` | JSON: `{"email":"...","password":"..."}` | Authenticate credentials and return `{token, user}`. |
| `GET` | `/api/auth/me` | — | Return `{id, email}` for the Bearer JWT user. |

### Protected RAG endpoints

All endpoints below require an `Authorization: Bearer <JWT>` header.

| Method | Endpoint | Body | Description |
| --- | --- | --- | --- |
| `GET` | `/api/documents` | — | List the current user’s catalogued documents and chunk counts. |
| `POST` | `/api/documents` | JSON: `{"source":"notes.txt","text":"..."}` | Index pasted text. `source` defaults to `pasted-text`. |
| `POST` | `/api/upload` | Multipart form: `file`, optional `source` | Extract and index a PDF or plain-text file. |
| `POST` | `/api/chat` | JSON: `{"message":"What does the document say?"}` | Retrieve up to 12 candidate chunks, rerank to top 4 with Gemini, and answer the question. |

## RAG flow

1. A user registers or signs in and receives a signed JWT.
2. The user submits pasted text or uploads a file.
3. The server extracts text, then splits it into overlapping chunks.
4. Gemini generates embeddings and Qdrant stores those chunks with the user ID and source metadata.
5. On chat, Qdrant retrieves up to 12 candidate chunks scoped to that user.
6. Gemini scores and reranks the candidates down to the top 4 (falling back to vector order if reranking fails).
7. Those top 4 passages are included as context for Gemini’s answer, along with the user’s in-memory chat history.

## Project layout

```text
.
├── main.py                        # FastAPI app wiring, CORS, exception handlers, static UI
├── pyproject.toml                 # Project metadata and uv dependencies
├── uv.lock                        # Locked dependency tree
├── app/
│   ├── config.py                  # Settings and .env loader
│   ├── schemas.py                 # Pydantic request/response models
│   ├── auth/
│   │   ├── jwt.py                 # HS256 JWT creation and verification (PyJWT)
│   │   └── users.py               # SQLite UserStore with scrypt password hashing
│   ├── api/
│   │   ├── auth_routes.py         # /api/auth/register, /login, /me
│   │   └── routes.py              # Document, upload, and chat route handlers
│   ├── llm/
│   │   ├── gemini.py              # LangChain Google Gemini chat & embedding client
│   │   └── reranker.py            # Gemini structured-output relevance reranker
│   ├── middleware/
│   │   └── auth.py                # Bearer JWT verification dependency
│   └── store/
│       └── store.py               # Qdrant vector store, chunking, listing, and search
├── tests/                         # Pytest unit and integration tests
└── frontend/                      # Minimalist React + Vite frontend
    ├── public/favicon.svg         # Minimalist app icon
    ├── src/
    │   ├── api/client.js          # JWT auth & /api/* fetch helpers
    │   ├── components/            # AuthForm, DocumentPanel, and ChatPanel
    │   ├── App.jsx                # Auth session gate and workspace layout
    │   ├── main.jsx               # React root entrypoint
    │   └── styles.css             # Minimalist light theme styles
    └── vite.config.js             # Vite dev proxy and Vitest configuration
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

The test suites use an in-memory SQLite database, an in-memory Qdrant client, and deterministic/mocked external services so all tests run offline without external credentials.

## Current limitations

- Chat history is held in process memory; it is lost when the server restarts and is not shared across multiple workers/instances.
- Uploaded files are read fully into memory. Add file-size limits before exposing the app publicly.
- Non-PDF uploads are treated as plain text. Scanned PDFs or unsupported formats may not produce extractable text.
- The Qdrant collection is named `documents`; use a separate cluster or collection strategy for environments that must be isolated.

## Security notes

Keep `.env`, `JWT_SECRET`, Gemini keys, Qdrant API keys, and Cloudinary credentials out of source control. Before deploying, set a strong persistent `JWT_SECRET`, serve the app over HTTPS, restrict CORS to known origins, and enforce upload size/type limits.
