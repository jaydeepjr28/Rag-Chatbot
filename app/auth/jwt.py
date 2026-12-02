"""JWT token creation and verification using PyJWT."""

from datetime import datetime, timedelta, timezone
from typing import Any

import jwt


def create_access_token(
    *,
    user_id: str,
    email: str,
    secret: str,
    expires_minutes: int = 1440,
    algorithm: str = "HS256",
) -> str:
    """Mint a signed JWT access token containing subject and email claims."""
    if not secret:
        raise ValueError("JWT secret must not be empty")

    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": user_id,
        "email": email,
        "iat": now,
        "exp": now + timedelta(minutes=expires_minutes),
    }
    return jwt.encode(payload, secret, algorithm=algorithm)


def decode_access_token(
    token: str,
    *,
    secret: str,
    algorithm: str = "HS256",
) -> dict[str, Any]:
    """Verify signature and expiration on a JWT and return its decoded claims."""
    if not secret:
        raise jwt.InvalidTokenError("JWT_SECRET is not configured")

    return jwt.decode(token, secret, algorithms=[algorithm])
