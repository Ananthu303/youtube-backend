from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("email", "auth_provider", name="uq_users_email_auth_provider"),
        UniqueConstraint("firebase_uid", name="uq_users_firebase_uid"),
        CheckConstraint("auth_provider IN ('email', 'google')", name="ck_users_auth_provider"),
        CheckConstraint("role IN ('member', 'admin', 'subadmin')", name="ck_users_role"),
        CheckConstraint("status IN ('active', 'disabled')", name="ck_users_status"),
        CheckConstraint(
            "(auth_provider = 'email' AND password_hash IS NOT NULL AND firebase_uid IS NULL) "
            "OR (auth_provider = 'google' AND password_hash IS NULL AND firebase_uid IS NOT NULL)",
            name="ck_users_provider_credentials",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    password_hash: Mapped[str | None] = mapped_column(String(255))
    auth_provider: Mapped[str] = mapped_column(String(16), nullable=False)
    firebase_uid: Mapped[str | None] = mapped_column(String(128))
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="member", server_default="member")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active", server_default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())
