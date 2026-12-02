import firebase_admin
from firebase_admin import auth as firebase_auth
from firebase_admin import credentials as firebase_credentials
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import hash_password, verify_password
from app.models.user import User


def normalize_email(email: str) -> str:
    return email.strip().lower()


async def register_email(db: AsyncSession, email: str, password: str) -> User:
    email = normalize_email(email)
    existing = await db.scalar(
        select(User).where(User.email == email, User.auth_provider == "email")
    )
    if existing is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Email account already exists")

    user = User(
        email=email, password_hash=hash_password(password), auth_provider="email"
    )
    db.add(user)
    try:
        await db.commit()
        await db.refresh(user)
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Email account already exists"
        ) from None
    return user


async def authenticate_email(db: AsyncSession, email: str, password: str) -> User:
    user = await db.scalar(
        select(User).where(
            User.email == normalize_email(email), User.auth_provider == "email"
        )
    )
    if (
        user is None
        or user.password_hash is None
        or not verify_password(password, user.password_hash)
    ):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    if user.status != "active":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Account is disabled")
    return user


def verify_google_token(id_token: str) -> dict:
    try:
        try:
            firebase_admin.get_app()
        except ValueError:
            credential = (
                firebase_credentials.Certificate(settings.FIREBASE_CREDENTIALS_PATH)
                if settings.FIREBASE_CREDENTIALS_PATH
                else None
            )
            firebase_admin.initialize_app(credential)
        claims = firebase_auth.verify_id_token(id_token)
    except (
        ValueError,
        firebase_auth.InvalidIdTokenError,
        firebase_auth.ExpiredIdTokenError,
        firebase_auth.RevokedIdTokenError,
        firebase_auth.UserDisabledError,
    ):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "Invalid Firebase ID token"
        ) from None

    if (
        claims.get("firebase", {}).get("sign_in_provider") != "google.com"
        or not claims.get("email_verified")
        or not claims.get("email")
        or not claims.get("uid")
    ):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "A verified Google account is required"
        )
    return claims


async def authenticate_google(db: AsyncSession, id_token: str) -> User:
    claims = verify_google_token(id_token)
    uid = claims["uid"]
    user = await db.scalar(select(User).where(User.firebase_uid == uid))
    if user is not None:
        if user.status != "active":
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Account is disabled")
        return user

    email = normalize_email(claims["email"])
    existing = await db.scalar(
        select(User).where(User.email == email, User.auth_provider == "google")
    )
    if existing is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Google email belongs to another Firebase account"
        )

    user = User(
        email=email, auth_provider="google", firebase_uid=uid, password_hash=None
    )
    db.add(user)
    try:
        await db.commit()
        await db.refresh(user)
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Google account already exists"
        ) from None
    return user
