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
    jwt_secret: str = ""
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440
    database_path: str = "data/users.db"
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

    raw_expire = os.getenv("JWT_EXPIRE_MINUTES", "").strip()
    jwt_expire_minutes = int(raw_expire) if raw_expire else 1440

    return Settings(
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        gemini_model=os.getenv("GEMINI_MODEL", "").strip() or "gemini-2.0-flash",
        gemini_embedding_model=(
            os.getenv("GEMINI_EMBEDDING_MODEL", "").strip() or "text-embedding-004"
        ),
        jwt_secret=os.getenv("JWT_SECRET", "").strip(),
        jwt_algorithm=os.getenv("JWT_ALGORITHM", "").strip() or "HS256",
        jwt_expire_minutes=jwt_expire_minutes,
        database_path=os.getenv("DATABASE_PATH", "").strip() or "data/users.db",
        qdrant_url=os.getenv("QDRANT_URL", "").strip(),
        qdrant_api_key=os.getenv("QDRANT_API_KEY", "").strip(),
        cloudinary_url=os.getenv("CLOUDINARY_URL", "").strip(),
        port=port,
        chat_timeout_seconds=chat_timeout,
    )
