import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, Mock, patch

import jwt
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import create_access_token, create_refresh_token, hash_password, verify_password
from app.dependencies.auth import get_current_user
from app.routers.auth import refresh
from app.schemas.auth import RefreshTokenRequest
from app.models.base import Base
from app.models.user import User
from app.services.auth import authenticate_email, authenticate_google, register_email


class AuthSeparationTests(unittest.IsolatedAsyncioTestCase):
    async def test_refresh_returns_new_token_pair_for_active_user(self):
        now = datetime.now(timezone.utc)
        user = User(id=7, email="user@example.com", auth_provider="email", role="member", status="active", created_at=now, updated_at=now)
        db = AsyncMock()
        db.get.return_value = user
        result = await refresh(RefreshTokenRequest(refresh_token=create_refresh_token(7)), db)
        access = jwt.decode(result.access_token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        refreshed = jwt.decode(result.refresh_token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        self.assertEqual((access["sub"], access["type"]), ("7", "access"))
        self.assertEqual((refreshed["sub"], refreshed["type"]), ("7", "refresh"))
        self.assertEqual(result.access_token_expires_at, datetime.fromtimestamp(access["exp"], timezone.utc))
        self.assertEqual(result.refresh_token_expires_at, datetime.fromtimestamp(refreshed["exp"], timezone.utc))
        self.assertNotIn("user", result.model_dump())
        self.assertEqual(db.get.await_args.args[1], 7)

    async def test_refresh_rejects_access_token(self):
        db = AsyncMock()
        with self.assertRaises(HTTPException) as error:
            await refresh(RefreshTokenRequest(refresh_token=create_access_token(7)), db)
        self.assertEqual(error.exception.status_code, 401)
        db.get.assert_not_awaited()

    async def test_refresh_rejects_expired_token(self):
        db = AsyncMock()
        expired = jwt.encode(
            {"sub": "7", "type": "refresh", "iat": datetime.now(timezone.utc) - timedelta(days=8),
             "exp": datetime.now(timezone.utc) - timedelta(days=1)},
            settings.SECRET_KEY,
            algorithm=settings.ALGORITHM,
        )
        with self.assertRaises(HTTPException) as error:
            await refresh(RefreshTokenRequest(refresh_token=expired), db)
        self.assertEqual(error.exception.status_code, 401)
        db.get.assert_not_awaited()

    async def test_refresh_rejects_disabled_user(self):
        db = AsyncMock()
        db.get.return_value = User(id=7, status="disabled")
        with self.assertRaises(HTTPException) as error:
            await refresh(RefreshTokenRequest(refresh_token=create_refresh_token(7)), db)
        self.assertEqual(error.exception.status_code, 401)

    async def test_me_rejects_refresh_token(self):
        db = AsyncMock()
        credentials = Mock(credentials=create_refresh_token(7))
        with self.assertRaises(HTTPException) as error:
            await get_current_user(credentials, db)
        self.assertEqual(error.exception.status_code, 401)
        db.get.assert_not_awaited()

    async def test_registration_checks_only_email_provider(self):
        db = AsyncMock()
        db.add = Mock()
        db.scalar.return_value = None
        with patch("app.services.auth.hash_password", return_value="hashed"):
            user = await register_email(db, "User@Gmail.com", "password123")
        self.assertEqual((user.email, user.auth_provider), ("user@gmail.com", "email"))
        self.assertEqual(user.password_hash, "hashed")
        self.assertTrue(db.add.called)

    async def test_google_login_looks_up_uid_not_email(self):
        db = AsyncMock()
        db.add = Mock()
        db.scalar.return_value = None
        claims = {"uid": "firebase-1", "email": "user@gmail.com", "email_verified": True,
                  "firebase": {"sign_in_provider": "google.com"}}
        with patch("app.services.auth.firebase_auth.verify_id_token", return_value=claims):
            user = await authenticate_google(db, "firebase-token")
        self.assertEqual((user.email, user.auth_provider, user.firebase_uid),
                         ("user@gmail.com", "google", "firebase-1"))
        self.assertIsNone(user.password_hash)
        self.assertEqual(db.scalar.await_count, 2)
        first_query = str(db.scalar.await_args_list[0].args[0].compile(compile_kwargs={"literal_binds": True}))
        self.assertIn("users.firebase_uid = 'firebase-1'", first_query)

    async def test_google_login_returns_existing_user_on_second_login(self):
        db = AsyncMock()
        db.add = Mock()
        existing = User(id=1, email="user@gmail.com", auth_provider="google", firebase_uid="firebase-1", status="active")
        db.scalar.side_effect = [None, None, existing]
        claims = {"uid": "firebase-1", "email": "user@gmail.com", "email_verified": True,
                  "firebase": {"sign_in_provider": "google.com"}}

        with patch("app.services.auth.firebase_auth.verify_id_token", return_value=claims):
            first = await authenticate_google(db, "firebase-token")
            second = await authenticate_google(db, "firebase-token")

        self.assertEqual(first.firebase_uid, second.firebase_uid)
        self.assertIs(second, existing)
        self.assertEqual(db.add.call_count, 1)
        self.assertEqual(db.scalar.await_count, 3)

    async def test_email_login_rejects_google_account(self):
        db = AsyncMock()
        db.scalar.return_value = None
        with self.assertRaises(Exception):
            await authenticate_email(db, "user@gmail.com", "password123")
        query = str(db.scalar.await_args.args[0].compile(compile_kwargs={"literal_binds": True}))
        self.assertIn("users.auth_provider = 'email'", query)

    async def test_firebase_password_provider_is_rejected(self):
        db = AsyncMock()
        claims = {"uid": "firebase-1", "email": "user@gmail.com", "email_verified": True,
                  "firebase": {"sign_in_provider": "password"}}
        with patch("app.services.auth.firebase_auth.verify_id_token", return_value=claims):
            with self.assertRaises(HTTPException) as error:
                await authenticate_google(db, "firebase-token")
        self.assertEqual(error.exception.status_code, 401)
        db.scalar.assert_not_awaited()


class DatabaseAndTokenTests(unittest.TestCase):
    def test_same_email_can_have_separate_provider_accounts(self):
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        with Session(engine) as db:
            email_user = User(email="user@gmail.com", auth_provider="email", password_hash="hashed")
            google_user = User(email="user@gmail.com", auth_provider="google", firebase_uid="firebase-1")
            db.add_all([email_user, google_user])
            db.commit()
            self.assertNotEqual(email_user.id, google_user.id)
            db.add(User(email="user@gmail.com", auth_provider="email", password_hash="other"))
            with self.assertRaises(IntegrityError):
                db.commit()
        engine.dispose()

    def test_jwt_subject_is_database_user_id(self):
        token1 = create_access_token(1)
        token2 = create_access_token(2)
        claims1 = jwt.decode(token1, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        claims2 = jwt.decode(token2, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        self.assertEqual((claims1["sub"], claims2["sub"]), ("1", "2"))

    def test_token_expiries_use_settings(self):
        access = jwt.decode(create_access_token(1), settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        refresh_claims = jwt.decode(create_refresh_token(1), settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        self.assertEqual(access["exp"] - access["iat"], settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60)
        self.assertEqual(refresh_claims["exp"] - refresh_claims["iat"], settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400)

    def test_password_is_hashed_and_verified(self):
        password_hash = hash_password("password123")
        self.assertNotEqual(password_hash, "password123")
        self.assertTrue(verify_password("password123", password_hash))
        self.assertFalse(verify_password("wrong-password", password_hash))


if __name__ == "__main__":
    unittest.main()
