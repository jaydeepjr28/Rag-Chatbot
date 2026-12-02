"""SQLite-backed user credential store with scrypt password hashing."""

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import hmac
from pathlib import Path
import re
import secrets
import sqlite3
import threading
import uuid

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD_LENGTH = 8
SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_KEYLEN = 32


class DuplicateEmailError(ValueError):
    """Raised when attempting to register an already-used email address."""


class ValidationError(ValueError):
    """Raised when registration input fails validation."""


@dataclass(frozen=True)
class UserRecord:
    """Stored user record."""

    id: str
    email: str
    password_hash: str
    created_at: str


def normalize_email(email: str) -> str:
    """Normalize and validate an email address."""
    cleaned = email.strip().lower()
    if not EMAIL_PATTERN.match(cleaned):
        raise ValidationError("invalid email address")
    return cleaned


def hash_password(password: str) -> str:
    """Hash a plaintext password using salted scrypt."""
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=SCRYPT_KEYLEN,
    )
    return f"scrypt${salt.hex()}${derived.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored scrypt hash in constant time."""
    parts = stored_hash.split("$")
    if len(parts) != 3 or parts[0] != "scrypt":
        return False

    try:
        salt = bytes.fromhex(parts[1])
        expected = bytes.fromhex(parts[2])
    except ValueError:
        return False

    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=len(expected),
    )
    return hmac.compare_digest(derived, expected)


class UserStore:
    """Thread-safe SQLite user account repository."""

    def __init__(self, db_path: str = "data/users.db") -> None:
        self.db_path = db_path
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)

        self._lock = threading.Lock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    email TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def create_user(self, email: str, password: str) -> UserRecord:
        """Validate email/password, hash password, and persist a new user."""
        normalized_email = normalize_email(email)
        if len(password) < MIN_PASSWORD_LENGTH:
            raise ValidationError(
                f"password must be at least {MIN_PASSWORD_LENGTH} characters"
            )

        record = UserRecord(
            id=str(uuid.uuid4()),
            email=normalized_email,
            password_hash=hash_password(password),
            created_at=datetime.now(timezone.utc).isoformat(),
        )

        with self._lock:
            try:
                self._conn.execute(
                    "INSERT INTO users (id, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
                    (record.id, record.email, record.password_hash, record.created_at),
                )
                self._conn.commit()
            except sqlite3.IntegrityError as exc:
                raise DuplicateEmailError("email already registered") from exc

        return record

    def authenticate_user(self, email: str, password: str) -> UserRecord | None:
        """Return the matching UserRecord if credentials are valid, otherwise None."""
        cleaned_email = email.strip().lower()
        if not cleaned_email or not password:
            return None

        with self._lock:
            row = self._conn.execute(
                "SELECT id, email, password_hash, created_at FROM users WHERE email = ?",
                (cleaned_email,),
            ).fetchone()

        if row is None:
            return None

        if not verify_password(password, row["password_hash"]):
            return None

        return UserRecord(
            id=row["id"],
            email=row["email"],
            password_hash=row["password_hash"],
            created_at=row["created_at"],
        )

    def get_user_by_id(self, user_id: str) -> UserRecord | None:
        """Fetch a user by ID."""
        with self._lock:
            row = self._conn.execute(
                "SELECT id, email, password_hash, created_at FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()

        if row is None:
            return None

        return UserRecord(
            id=row["id"],
            email=row["email"],
            password_hash=row["password_hash"],
            created_at=row["created_at"],
        )
