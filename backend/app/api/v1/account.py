import secrets
from datetime import UTC, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import current_user
from app.core.security import SESSION_COOKIE, decrypt, encrypt, same_origin
from app.models import LinkedInConnection, User
from app.services import email
from app.services.slack import SLACK_ID
from app.services.slack import is_configured as slack_configured

router = APIRouter(prefix="/account", tags=["account"])


class Me(BaseModel):
    id: int
    email: str | None
    name: str
    timezone: str
    has_gemini_key: bool
    gemini_key_hint: str | None  # last 4 characters, so the user can tell which key is stored
    linkedin_connected: bool
    linkedin_name: str | None
    linkedin_expires_at: datetime | None
    google_connected: bool
    email_alerts: bool
    email_alerts_available: bool  # the server has an email sender configured
    slack_connected: bool
    slack_user_id: str | None
    slack_token_hint: str | None
    slack_secret_hint: str | None
    slack_actions_url: str | None
    slack_events_url: str | None


@router.get("", response_model=Me)
async def me(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    li = await db.get(LinkedInConnection, user.id)
    live = li is not None and li.expires_at > datetime.now(UTC)
    slack_ok = slack_configured(user)
    base = get_settings().public_url.rstrip("/")
    return Me(
        id=user.id,
        email=user.email,
        name=user.name,
        timezone=user.timezone,
        has_gemini_key=bool(user.gemini_key_enc),
        gemini_key_hint=decrypt(user.gemini_key_enc)[-4:] if user.gemini_key_enc else None,
        linkedin_connected=live,
        linkedin_name=li.name if li else None,
        linkedin_expires_at=li.expires_at if li else None,
        google_connected=bool(user.google_sub),
        email_alerts=user.email_alerts,
        email_alerts_available=email.configured(),
        slack_connected=slack_ok,
        slack_user_id=user.slack_user_id,
        slack_token_hint=decrypt(user.slack_bot_token_enc)[-4:] if user.slack_bot_token_enc else None,
        slack_secret_hint=decrypt(user.slack_signing_secret_enc)[-4:] if user.slack_signing_secret_enc else None,
        slack_actions_url=f"{base}/api/v1/slack/{user.slack_webhook_token}/actions" if slack_ok else None,
        slack_events_url=f"{base}/api/v1/slack/{user.slack_webhook_token}/events" if slack_ok else None,
    )


class AccountUpdate(BaseModel):
    timezone: str | None = Field(None, max_length=64)
    name: str | None = Field(None, max_length=200)
    email_alerts: bool | None = None


@router.patch("", dependencies=[Depends(same_origin)], response_model=Me)
async def update(body: AccountUpdate, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    if body.timezone is not None:
        try:
            ZoneInfo(body.timezone)
        except (ZoneInfoNotFoundError, ValueError):
            raise HTTPException(422, "Unknown time zone") from None
        user.timezone = body.timezone
    if body.name is not None:
        user.name = body.name.strip()
    if body.email_alerts is not None:
        user.email_alerts = body.email_alerts
    await db.commit()
    return await me(user, db)


class GeminiKey(BaseModel):
    key: str = Field(min_length=20, max_length=200)


@router.put("/gemini-key", dependencies=[Depends(same_origin)], status_code=204)
async def set_gemini_key(body: GeminiKey, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    user.gemini_key_enc = encrypt(body.key.strip())
    await db.commit()


@router.delete("/gemini-key", dependencies=[Depends(same_origin)], status_code=204)
async def delete_gemini_key(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    user.gemini_key_enc = None
    await db.commit()


class SlackConfig(BaseModel):
    bot_token: str | None = Field(None, max_length=300)
    signing_secret: str | None = Field(None, max_length=200)
    slack_user_id: str = Field(min_length=7, max_length=32)


@router.put("/slack", dependencies=[Depends(same_origin)], response_model=Me)
async def set_slack(body: SlackConfig, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    member_id = body.slack_user_id.strip().upper()
    if not SLACK_ID.match(member_id):
        raise HTTPException(422, "Slack member ID must look like U0123ABCD")
    token = (body.bot_token or "").strip()
    secret = (body.signing_secret or "").strip()
    if token:
        if not token.startswith("xoxb-") or len(token) < 20:
            raise HTTPException(422, "Slack Bot Token must start with xoxb-")
        user.slack_bot_token_enc = encrypt(token)
    elif not user.slack_bot_token_enc:
        raise HTTPException(422, "Slack Bot Token is required")
    if secret:
        if len(secret) < 16:
            raise HTTPException(422, "Slack Signing Secret looks too short")
        user.slack_signing_secret_enc = encrypt(secret)
    elif not user.slack_signing_secret_enc:
        raise HTTPException(422, "Slack Signing Secret is required")
    user.slack_user_id = member_id
    if not user.slack_webhook_token:
        user.slack_webhook_token = secrets.token_urlsafe(24)
    await db.commit()
    return await me(user, db)


@router.delete("/slack", dependencies=[Depends(same_origin)], status_code=204)
async def delete_slack(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    user.slack_bot_token_enc = None
    user.slack_signing_secret_enc = None
    user.slack_user_id = None
    user.slack_webhook_token = None
    await db.commit()


@router.delete("", dependencies=[Depends(same_origin)], status_code=204)
async def delete_account(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    """Deletes the user and everything they own (cascade): posts, ideas, feedback, profile, LinkedIn token, Gemini key."""
    await db.delete(user)
    await db.commit()
    r = Response(status_code=204)
    r.delete_cookie(SESSION_COOKIE, path="/")
    return r
