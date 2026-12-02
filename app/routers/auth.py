import jwt
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.api_paths import (
    AUTH,
    AUTH_BASE,
    AUTH_GOOGLE,
    AUTH_LOGIN,
    AUTH_ME,
    AUTH_REFRESH,
    AUTH_REGISTER,
)
from app.core.config import settings
from app.core.database import get_db
from app.core.security import create_access_token, create_refresh_token, decode_token
from app.dependencies.auth import get_current_user
from app.models.user import User
from app.schemas.auth import (
    EmailCredentials,
    GoogleCredentials,
    RefreshTokenRequest,
    TokenResponse,
    UserResponse,
)
from app.services.auth import authenticate_email, authenticate_google, register_email

router = APIRouter(prefix=AUTH_BASE, tags=[AUTH])


def token_response(user: User) -> TokenResponse:
    access_token = create_access_token(user.id)
    refresh_token = create_refresh_token(user.id)
    access_exp = jwt.decode(
        access_token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM]
    )["exp"]
    refresh_exp = jwt.decode(
        refresh_token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM]
    )["exp"]
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        access_token_expires_at=datetime.fromtimestamp(access_exp, timezone.utc),
        refresh_token_expires_at=datetime.fromtimestamp(refresh_exp, timezone.utc),
    )


@router.post(
    AUTH_REGISTER, response_model=TokenResponse, status_code=status.HTTP_201_CREATED
)
async def register(
    payload: EmailCredentials, db: AsyncSession = Depends(get_db)
) -> TokenResponse:
    return token_response(await register_email(db, payload.email, payload.password))


@router.post(AUTH_LOGIN, response_model=TokenResponse)
async def login(
    payload: EmailCredentials, db: AsyncSession = Depends(get_db)
) -> TokenResponse:
    return token_response(await authenticate_email(db, payload.email, payload.password))


@router.post(AUTH_GOOGLE, response_model=TokenResponse)
async def google_login(
    payload: GoogleCredentials, db: AsyncSession = Depends(get_db)
) -> TokenResponse:
    return token_response(await authenticate_google(db, payload.id_token))


@router.get(AUTH_ME, response_model=UserResponse)
async def me(user: User = Depends(get_current_user)) -> User:
    return user


@router.post(AUTH_REFRESH, response_model=TokenResponse)
async def refresh(
    payload: RefreshTokenRequest, db: AsyncSession = Depends(get_db)
) -> TokenResponse:
    try:
        user_id = decode_token(payload.refresh_token, "refresh")
    except jwt.PyJWTError:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "Invalid refresh token"
        ) from None
    user = await db.get(User, user_id)
    if user is None or user.status != "active":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid refresh token")
    return token_response(user)
