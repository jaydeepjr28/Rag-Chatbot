"""Application configuration and .env loading."""

from dataclasses import dataclass
import os
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    """Runtime configuration loaded from environment variables."""

    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"
    gemini_embedding_model: str = "text-embedding-004"
    clerk_secret_key: str = ""
    qdrant_url: str = ""
    qdrant_api_key: str = ""
    cloudinary_url: str = ""
    port: int = 8080
    chat_timeout_seconds: float = 55.0


def load_settings(env_file: str | Path = ".env") -> Settings:
    """Load environment variables from .env without overriding existing process env vars."""
    env_path = Path(env_file)
    if env_path.is_file():
        load_dotenv(dotenv_path=env_path, override=False)

    raw_port = os.getenv("PORT", "").strip()
    port = int(raw_port) if raw_port else 8080

    raw_timeout = os.getenv("CHAT_TIMEOUT_SECONDS", "").strip()
    chat_timeout = float(raw_timeout) if raw_timeout else 55.0

    return Settings(
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        gemini_model=os.getenv("GEMINI_MODEL", "").strip() or "gemini-2.0-flash",
        gemini_embedding_model=(
            os.getenv("GEMINI_EMBEDDING_MODEL", "").strip() or "text-embedding-004"
        ),
        clerk_secret_key=os.getenv("CLERK_SECRET_KEY", "").strip(),
        qdrant_url=os.getenv("QDRANT_URL", "").strip(),
        qdrant_api_key=os.getenv("QDRANT_API_KEY", "").strip(),
        cloudinary_url=os.getenv("CLOUDINARY_URL", "").strip(),
        port=port,
        chat_timeout_seconds=chat_timeout,
    )
