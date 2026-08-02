# Simple RAG Chatbot (Beginner Friendly!)

This is a simple, easy-to-read Retrieval-Augmented Generation (RAG) chatbot built in Go. It allows you to upload documents (or paste text) and then ask an AI questions about those documents!

We built this project specifically to be easy to read and understand for beginners learning Go. The code is heavily commented and avoids overly complex patterns.

## Tech Stack

- **Backend**: Go with the **Gin Web Framework**
- **AI / Embeddings**: **Google Gemini API** (for answering questions and generating text embeddings)
- **Vector Database**: **Qdrant** (for saving documents and searching through them)
- **Authentication**: **Clerk** (to handle user logins)
- **File Storage**: **Cloudinary** (optional, for hosting uploaded files)
- **Frontend**: A single static HTML page served directly from the `web/static` folder.

## Getting Started

### 1. Requirements

You will need the following accounts/keys to run this project:
- **Go 1.22+** installed on your computer.
- **Google Gemini API Key**: Get one for free at [Google AI Studio](https://aistudio.google.com).
- **Qdrant Database URL & API Key**: Get a free managed cluster at [Qdrant Cloud](https://cloud.qdrant.io/).
- **Clerk Secret Key**: Set up an application at [Clerk](https://clerk.com/) to handle user authentication.
- **Cloudinary URL** (Optional): Get an account at [Cloudinary](https://cloudinary.com/) if you want to save file uploads.

### 2. Configuration

Create a file named `.env` in the root folder of this project, and fill in your keys:

```env
GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-2.0-flash

QDRANT_URL=your_qdrant_cluster_url
QDRANT_API_KEY=your_qdrant_api_key

CLERK_SECRET_KEY=your_clerk_secret_key

# Optional (leave blank if you don't want to save uploaded files)
CLOUDINARY_URL=your_cloudinary_url
```

### 3. Run the Server

Open your terminal in this folder and run:

```bash
go run .
```

Then open your web browser and go to `http://localhost:8080`.

## How it Works (The RAG Process)

1. **Upload/Paste**: When you add a document, the server breaks the text down into small paragraphs (chunks).
2. **Embedding**: We send each chunk to the Gemini API, which turns the text into a long list of numbers (an embedding). 
3. **Database**: We save these numbers in our Qdrant database.
4. **Asking Questions**: When you ask a question, we turn your question into an embedding too.
5. **Searching**: We ask Qdrant to find the document chunks whose embeddings are mathematically closest to your question's embedding.
6. **Generating an Answer**: We send your original question AND the document chunks we found back to the Gemini AI and ask it to generate an answer based *only* on the text we found.

## API Endpoints

Our server exposes the following routes for our frontend:

| Method | Path             | Description                    |
|--------|------------------|--------------------------------|
| GET    | `/api/documents` | List all documents you've uploaded |
| POST   | `/api/documents` | Save pasted text as a document |
| POST   | `/api/upload`    | Upload an actual file (like a PDF) |
| POST   | `/api/chat`      | Ask the AI a question about your docs |

*(Note: All `/api/` routes require a valid Clerk Authentication token in the header!)*
