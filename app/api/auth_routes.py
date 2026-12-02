"""Authentication endpoints for registration, login, and current user inspection."""

import asyncio

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.auth.jwt import create_access_token
from app.auth.users import DuplicateEmailError, UserStore, ValidationError
from app.config import Settings
from app.middleware.auth import require_auth
from app.schemas import AuthResponse, LoginRequest, RegisterRequest, UserSchema

router = APIRouter(prefix="/api/auth")


def get_user_store(request: Request) -> UserStore:
    return request.app.state.users


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


@router.post("/register", status_code=status.HTTP_201_CREATED, response_model=AuthResponse)
async def register(
    payload: RegisterRequest,
    user_store: UserStore = Depends(get_user_store),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    """Create a new user account and return a signed JWT access token."""
    try:
        user = await asyncio.to_thread(
            user_store.create_user,
            payload.email,
            payload.password,
        )
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except DuplicateEmailError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    token = create_access_token(
        user_id=user.id,
        email=user.email,
        secret=settings.jwt_secret,
        expires_minutes=settings.jwt_expire_minutes,
        algorithm=settings.jwt_algorithm,
    )
    return AuthResponse(
        token=token,
        user=UserSchema(id=user.id, email=user.email),
    )


@router.post("/login", response_model=AuthResponse)
async def login(
    payload: LoginRequest,
    user_store: UserStore = Depends(get_user_store),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    """Verify email and password and issue a signed JWT access token."""
    user = await asyncio.to_thread(
        user_store.authenticate_user,
        payload.email,
        payload.password,
    )
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid email or password",
        )

    token = create_access_token(
        user_id=user.id,
        email=user.email,
        secret=settings.jwt_secret,
        expires_minutes=settings.jwt_expire_minutes,
        algorithm=settings.jwt_algorithm,
    )
    return AuthResponse(
        token=token,
        user=UserSchema(id=user.id, email=user.email),
    )


@router.get("/me", response_model=UserSchema)
async def me(
    user_id: str = Depends(require_auth),
    user_store: UserStore = Depends(get_user_store),
) -> UserSchema:
    """Return the authenticated user's profile."""
    user = await asyncio.to_thread(user_store.get_user_by_id, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="user not found",
        )
    return UserSchema(id=user.id, email=user.email)
