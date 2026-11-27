"""FastAPI entrypoint for The Stacks RAG Chatbot."""

from contextlib import asynccontextmanager
import logging
from pathlib import Path

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
import uvicorn

from app.api.routes import ChatHistoryStore, router as api_router
from app.config import Settings, load_settings
from app.llm.gemini import GeminiClient
from app.store.store import QdrantStore

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIST_DIR = BASE_DIR / "frontend" / "dist"
STATIC_DIR = BASE_DIR / "web" / "static"


def create_app(
    settings: Settings | None = None,
    llm_client: GeminiClient | None = None,
    store: QdrantStore | None = None,
) -> FastAPI:
    """Create and configure the FastAPI application."""

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        active_settings = settings or load_settings()
        if not active_settings.clerk_secret_key:
            logger.warning(
                "WARNING: CLERK_SECRET_KEY is not set. User login won't work."
            )

        active_llm = llm_client or GeminiClient(
            api_key=active_settings.gemini_api_key,
            model=active_settings.gemini_model,
            embedding_model=active_settings.gemini_embedding_model,
            timeout=active_settings.chat_timeout_seconds,
        )

        active_store = store
        if active_store is None:
            active_store = QdrantStore(
                qdrant_url=active_settings.qdrant_url,
                qdrant_api_key=active_settings.qdrant_api_key,
                llm_client=active_llm,
            )

        application.state.settings = active_settings
        application.state.llm = active_llm
        application.state.store = active_store
        application.state.history = ChatHistoryStore()
        yield

    application = FastAPI(
        title="The Stacks — RAG Chatbot",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization"],
    )

    @application.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
        _request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": str(exc.detail)},
        )

    @application.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        errors = exc.errors()
        message = "invalid json"
        if errors and errors[0].get("type") != "json_invalid":
            loc = ".".join(str(part) for part in errors[0].get("loc", []))
            if "file" in loc:
                message = "missing file"
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"error": message},
        )

    application.include_router(api_router)

    if (FRONTEND_DIST_DIR / "index.html").is_file():
        assets_dir = FRONTEND_DIST_DIR / "assets"
        if assets_dir.is_dir():
            application.mount(
                "/assets",
                StaticFiles(directory=str(assets_dir)),
                name="assets",
            )

        @application.get("/", include_in_schema=False)
        async def index() -> FileResponse:
            return FileResponse(FRONTEND_DIST_DIR / "index.html")

        favicon_file = FRONTEND_DIST_DIR / "favicon.svg"
        if favicon_file.is_file():
            @application.get("/favicon.svg", include_in_schema=False)
            async def favicon() -> FileResponse:
                return FileResponse(favicon_file)
    else:
        if STATIC_DIR.is_dir():
            application.mount(
                "/static",
                StaticFiles(directory=str(STATIC_DIR)),
                name="static",
            )

        @application.get("/", include_in_schema=False)
        async def index() -> FileResponse:
            return FileResponse(STATIC_DIR / "index.html")

    return application


app = create_app()


if __name__ == "__main__":
    cfg = load_settings()
    logger.info(
        "RAG chatbot is now running! Open your browser and go to http://localhost:%d",
        cfg.port,
    )
    uvicorn.run("main:app", host="0.0.0.0", port=cfg.port, reload=False)
