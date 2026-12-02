from datetime import UTC, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import current_user
from app.core.security import SESSION_COOKIE, decrypt, encrypt, same_origin
from app.models import LinkedInConnection, User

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


@router.get("", response_model=Me)
async def me(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    li = await db.get(LinkedInConnection, user.id)
    live = li is not None and li.expires_at > datetime.now(UTC)
    return Me(id=user.id, email=user.email, name=user.name, timezone=user.timezone, has_gemini_key=bool(user.gemini_key_enc),
              gemini_key_hint=decrypt(user.gemini_key_enc)[-4:] if user.gemini_key_enc else None,
              linkedin_connected=live, linkedin_name=li.name if li else None, linkedin_expires_at=li.expires_at if li else None,
              google_connected=bool(user.google_sub))


class AccountUpdate(BaseModel):
    timezone: str | None = Field(None, max_length=64)
    name: str | None = Field(None, max_length=200)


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


@router.delete("", dependencies=[Depends(same_origin)], status_code=204)
async def delete_account(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    """Deletes the user and everything they own (cascade): posts, ideas, feedback, profile, LinkedIn token, Gemini key."""
    await db.delete(user)
    await db.commit()
    r = Response(status_code=204)
    r.delete_cookie(SESSION_COOKIE, path="/")
    return r
