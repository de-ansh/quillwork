"""Who signs in as whom. Accounts link by email only when the provider says the email is verified."""
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import encrypt
from app.models import LinkedInConnection, Profile, User


class AccountConflict(ValueError):
    pass


async def _by(db: AsyncSession, **kw) -> User | None:
    return (await db.execute(select(User).filter_by(**kw))).scalar_one_or_none()


async def _resolve(db: AsyncSession, field: str, info: dict, current: User | None) -> User:
    """The user this provider identity belongs to: the signed-in user (connecting), its owner, a verified-email match, or new."""
    owner = await _by(db, **{field: info["sub"]})
    email = (info.get("email") or "").lower() if info.get("email_verified") else None
    if current:
        if owner and owner.id != current.id:
            raise AccountConflict("That account is already connected to another Quillwork account")
        user = current
    elif owner:
        user = owner
    elif email and (match := await _by(db, email=email)):
        user = match
    else:
        user = User(name=info.get("name") or "", profile=Profile())
        db.add(user)
    setattr(user, field, info["sub"])
    if email and not user.email and not await _by(db, email=email):
        user.email = email
    if not user.name:
        user.name = info.get("name") or ""
    return user


async def sign_in_linkedin(db: AsyncSession, info: dict, current: User | None = None) -> User:
    user = await _resolve(db, "linkedin_sub", info, current)
    await db.flush()
    conn = await db.get(LinkedInConnection, user.id)
    expires = datetime.now(UTC) + timedelta(seconds=info["expires_in"])
    if conn:
        conn.sub, conn.name, conn.access_token_enc, conn.expires_at = info["sub"], info["name"], encrypt(info["access_token"]), expires
    else:
        db.add(LinkedInConnection(user_id=user.id, sub=info["sub"], name=info["name"],
                                  access_token_enc=encrypt(info["access_token"]), expires_at=expires))
    await db.commit()
    return user


async def sign_in_google(db: AsyncSession, info: dict, current: User | None = None) -> User:
    user = await _resolve(db, "google_sub", info, current)
    await db.commit()
    return user
