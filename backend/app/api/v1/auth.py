"""Sign in with LinkedIn (also connects posting) or Google. Errors go back to the React sign-in page as ?error=."""
import secrets
import time
import urllib.parse

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import current_user, optional_user
from app.core.security import SESSION_COOKIE, make_session, same_origin, sign, unsign
from app.models import User
from app.services import accounts, oauth

router = APIRouter(prefix="/auth", tags=["auth"])
STATE_COOKIE, STATE_TTL = "qw_oauth", 600


def safe_next(path: str) -> str:
    return path if path.startswith("/") and not path.startswith("//") and "\\" not in path else "/"


def _start(url: str, fields: list[str], next_path: str) -> RedirectResponse:
    r = RedirectResponse(url, status_code=303)
    value = ".".join([*fields, str(int(time.time()) + STATE_TTL), oauth.b64url(safe_next(next_path).encode())])
    # Lax so it comes back on the provider's redirect; scoped to the auth routes
    r.set_cookie(STATE_COOKIE, sign(value), max_age=STATE_TTL, httponly=True, samesite="lax",
                 secure=get_settings().secure_cookies, path="/api/v1/auth")
    return r


def _state(request: Request, state: str, n: int) -> list[str]:
    """The fields stored at start: checks signature, expiry and that `state` matches (stops login CSRF)."""
    parts = (unsign(request.cookies.get(STATE_COOKIE)) or "").split(".")
    if len(parts) != n + 2 or not parts[n].isdigit() or int(parts[n]) < time.time() or not secrets.compare_digest(parts[0], state):
        raise ValueError("Sign-in expired or was started elsewhere: try again")
    return parts


def _finish(user: User | None, parts: list[str] | None, error: str | None) -> RedirectResponse:
    if error:
        r = RedirectResponse("/signin?error=" + urllib.parse.quote(error[:200]), status_code=303)
    else:
        nxt = oauth.base64.urlsafe_b64decode(parts[-1] + "=" * (-len(parts[-1]) % 4)).decode()
        r = RedirectResponse(safe_next(nxt), status_code=303)
        r.set_cookie(SESSION_COOKIE, make_session(user.id, user.session_version), max_age=get_settings().session_days * 86400,
                     httponly=True, samesite="lax", secure=get_settings().secure_cookies, path="/")
    r.delete_cookie(STATE_COOKIE, path="/api/v1/auth")
    return r


@router.get("/linkedin/start")
async def linkedin_start(next: str = "/"):
    if not get_settings().linkedin_client_id:
        return _finish(None, None, "LinkedIn sign-in is not set up")
    state = secrets.token_urlsafe(24)
    return _start(oauth.linkedin_auth_url(state), [state], next)


@router.get("/linkedin/callback")
async def linkedin_callback(request: Request, state: str = "", code: str = "", error: str = "", error_description: str = "",
                            db: AsyncSession = Depends(get_db), user: User | None = Depends(optional_user)):
    try:
        parts = _state(request, state, 1)
        if error or not code:
            raise ValueError(error_description or error or "LinkedIn sent no code")
        return _finish(await accounts.sign_in_linkedin(db, await oauth.linkedin_sign_in(code), user), parts, None)
    except ValueError as e:  # AccountConflict included
        return _finish(None, None, f"LinkedIn sign-in failed: {e}")


@router.get("/google/start")
async def google_start(next: str = "/"):
    if not get_settings().google_client_id:
        return _finish(None, None, "Google sign-in is not set up")
    state, verifier, nonce = secrets.token_urlsafe(24), secrets.token_urlsafe(48), secrets.token_urlsafe(24)
    return _start(oauth.google_auth_url(state, verifier, nonce), [state, verifier, nonce], next)


@router.get("/google/callback")
async def google_callback(request: Request, state: str = "", code: str = "", error: str = "",
                          db: AsyncSession = Depends(get_db), user: User | None = Depends(optional_user)):
    try:
        parts = _state(request, state, 3)
        if error or not code:
            raise ValueError(error or "Google sent no code")
        info = await oauth.google_sign_in(code, parts[1], parts[2])
        return _finish(await accounts.sign_in_google(db, info, user), parts, None)
    except ValueError as e:
        return _finish(None, None, f"Google sign-in failed: {e}")


@router.post("/signout", dependencies=[Depends(same_origin)])
async def signout():
    r = Response(status_code=204)
    r.delete_cookie(SESSION_COOKIE, path="/")
    return r


@router.post("/signout-everywhere", dependencies=[Depends(same_origin)])
async def signout_everywhere(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    user.session_version += 1
    await db.commit()
    r = Response(status_code=204)
    r.delete_cookie(SESSION_COOKIE, path="/")
    return r
