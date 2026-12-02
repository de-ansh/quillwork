from fastapi import Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import SESSION_COOKIE, read_session
from app.models import User


async def optional_user(request: Request, db: AsyncSession = Depends(get_db)) -> User | None:
    s = read_session(request.cookies.get(SESSION_COOKIE))
    if not s:
        return None
    user = await db.get(User, s[0])
    return user if user and user.session_version == s[1] else None


async def current_user(user: User | None = Depends(optional_user)) -> User:
    if not user:
        raise HTTPException(401, "Sign in first")
    return user
