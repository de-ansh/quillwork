from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, false, func, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str | None] = mapped_column(String(320), unique=True)  # verified emails only; used to link LinkedIn and Google
    name: Mapped[str] = mapped_column(String(200), default="")
    linkedin_sub: Mapped[str | None] = mapped_column(String(100), unique=True)
    google_sub: Mapped[str | None] = mapped_column(String(100), unique=True)
    timezone: Mapped[str] = mapped_column(String(64), default="UTC")  # IANA name; slots are in the user's local time
    gemini_key_enc: Mapped[str | None] = mapped_column(Text)  # the user's own Gemini API key, Fernet-encrypted
    slack_bot_token_enc: Mapped[str | None] = mapped_column(Text)  # the user's Slack Bot User OAuth Token, Fernet-encrypted
    slack_signing_secret_enc: Mapped[str | None] = mapped_column(Text)  # Slack App Signing Secret, Fernet-encrypted
    slack_user_id: Mapped[str | None] = mapped_column(String(32))  # Slack Member ID (e.g. U0123ABCD)
    slack_webhook_token: Mapped[str | None] = mapped_column(String(64), unique=True)  # routes Slack webhooks to this user
    email_alerts: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())  # draft ready, publish failed, LinkedIn expiring
    session_version: Mapped[int] = mapped_column(Integer, default=0)  # bump to sign out every session
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    linkedin: Mapped["LinkedInConnection | None"] = relationship(back_populates="user", cascade="all, delete-orphan")
    profile: Mapped["Profile | None"] = relationship(back_populates="user", cascade="all, delete-orphan")


class LinkedInConnection(Base):
    """The LinkedIn account a user posts to. The token lasts ~60 days and has no refresh token."""

    __tablename__ = "linkedin_connections"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    sub: Mapped[str] = mapped_column(String(100))
    name: Mapped[str] = mapped_column(String(200), default="")
    access_token_enc: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expiry_warned_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # the expires_at we already warned about

    user: Mapped[User] = relationship(back_populates="linkedin")


class Profile(Base):
    """What the AI knows about the user, and when they post."""

    __tablename__ = "profiles"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    about: Mapped[str] = mapped_column(Text, default="")
    voice: Mapped[str] = mapped_column(Text, default="")
    audience: Mapped[str] = mapped_column(Text, default="")
    formatting: Mapped[str] = mapped_column(Text, default="")
    hashtags: Mapped[str] = mapped_column(Text, default="")
    avoid: Mapped[str] = mapped_column(Text, default="")
    topics: Mapped[list] = mapped_column(JSON, default=list)
    days: Mapped[list] = mapped_column(JSON, default=list)  # ["Tue", "Fri"]
    times: Mapped[list] = mapped_column(JSON, default=list)  # ["10:30"], user's local time
    draft_hours_ahead: Mapped[int] = mapped_column(Integer, default=24)
    auto_suggest_ideas: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    link_in_comment: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())  # move links to the first comment
    model: Mapped[str] = mapped_column(String(100), default="gemini-3.8-flash")
    image_model: Mapped[str] = mapped_column(String(100), default="gemini-3.1-flash-image")

    user: Mapped[User] = relationship(back_populates="profile")
