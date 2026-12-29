"""Account and session tables (migration 0014)."""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

Timestamp = DateTime(timezone=True)
ROLES = "'soc_analyst', 'soc_manager', 'risk_owner', 'auditor', 'system_administrator'"


class UserRow(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint(f"role IN ({ROLES})", name="users_role"),)

    username: Mapped[str] = mapped_column(String(64), primary_key=True)  # lower case
    role: Mapped[str] = mapped_column(String(32))
    password_hash: Mapped[str] = mapped_column(Text)  # Argon2id, with its salt and parameters
    must_change_password: Mapped[bool] = mapped_column(Boolean)
    disabled: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(Timestamp)
    updated_at: Mapped[datetime] = mapped_column(Timestamp)


class SessionRow(Base):
    __tablename__ = "user_sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)  # never the token
    username: Mapped[str] = mapped_column(ForeignKey("users.username"), index=True)
    created_at: Mapped[datetime] = mapped_column(Timestamp)
    last_seen_at: Mapped[datetime] = mapped_column(Timestamp)
    expires_at: Mapped[datetime] = mapped_column(Timestamp)
    revoked_at: Mapped[datetime | None] = mapped_column(Timestamp)


class LoginFailureRow(Base):
    """Recent failed logins, for the rate limit. Old rows are deleted at the next login."""

    __tablename__ = "login_failures"
    __table_args__ = (
        Index("login_failures_by_name", "name_hash", "failed_at"),
        Index("login_failures_by_client", "client", "failed_at"),
    )

    failure_id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    # A hash: people sometimes type a password into the name field.
    name_hash: Mapped[str] = mapped_column(String(64))
    client: Mapped[str] = mapped_column(String(64))
    failed_at: Mapped[datetime] = mapped_column(Timestamp)
