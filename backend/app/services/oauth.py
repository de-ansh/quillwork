"""Talking to LinkedIn and Google for sign-in. Network calls only; the account rules live in services/accounts.py."""
import base64
import hashlib
import json
import time
import urllib.parse

import httpx

from app.core.config import get_settings

LINKEDIN_SCOPES = "openid profile email w_member_social"  # sign-in and posting in one consent


def redirect_uri(provider: str) -> str:
    return f"{get_settings().public_url.rstrip('/')}/api/v1/auth/{provider}/callback"


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def linkedin_auth_url(state: str) -> str:
    return "https://www.linkedin.com/oauth/v2/authorization?" + urllib.parse.urlencode({
        "response_type": "code", "client_id": get_settings().linkedin_client_id, "redirect_uri": redirect_uri("linkedin"),
        "state": state, "scope": LINKEDIN_SCOPES})


def google_auth_url(state: str, verifier: str, nonce: str) -> str:
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": get_settings().google_client_id, "redirect_uri": redirect_uri("google"), "response_type": "code",
        "scope": "openid email profile", "state": state, "nonce": nonce, "prompt": "select_account",
        "code_challenge": b64url(hashlib.sha256(verifier.encode()).digest()), "code_challenge_method": "S256"})


async def _post_form(url: str, data: dict) -> dict:
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.post(url, data=data)
    if r.status_code != 200:
        raise ValueError(f"{urllib.parse.urlparse(url).hostname} {r.status_code}: {r.text[:200]}")
    return r.json()


async def linkedin_sign_in(code: str) -> dict:
    """Exchange the code; returns {sub, name, email, email_verified, access_token, expires_in}."""
    s = get_settings()
    tok = await _post_form("https://www.linkedin.com/oauth/v2/accessToken", {
        "grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri("linkedin"),
        "client_id": s.linkedin_client_id, "client_secret": s.linkedin_client_secret})
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.get("https://api.linkedin.com/v2/userinfo", headers={"Authorization": f"Bearer {tok['access_token']}"})
    if r.status_code != 200:
        raise ValueError(f"LinkedIn userinfo {r.status_code}")
    me = r.json()
    return {"sub": me["sub"], "name": me.get("name", ""), "email": me.get("email"), "email_verified": me.get("email_verified") is True,
            "access_token": tok["access_token"], "expires_in": int(tok.get("expires_in", 0))}


def google_claims(id_token: str, nonce: str, now: float | None = None) -> dict:
    """Checked claims of a Google ID token. The signature isn't checked: the token came straight from Google's token
    endpoint over TLS, which OpenID Connect Core 3.1.3.7 accepts in its place."""
    try:
        payload = id_token.split(".")[1]
        c = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except (IndexError, ValueError):
        raise ValueError("unreadable ID token") from None
    if c.get("iss") not in ("https://accounts.google.com", "accounts.google.com") or c.get("aud") != get_settings().google_client_id:
        raise ValueError("token is not for this app")
    if c.get("exp", 0) <= (time.time() if now is None else now) or str(c.get("nonce", "")) != nonce:
        raise ValueError("token expired or replayed")
    return {"sub": c["sub"], "name": c.get("name", ""), "email": c.get("email"), "email_verified": c.get("email_verified") is True}


async def google_sign_in(code: str, verifier: str, nonce: str) -> dict:
    s = get_settings()
    tok = await _post_form("https://oauth2.googleapis.com/token", {
        "code": code, "client_id": s.google_client_id, "client_secret": s.google_client_secret,
        "redirect_uri": redirect_uri("google"), "grant_type": "authorization_code", "code_verifier": verifier})
    return google_claims(tok.get("id_token", ""), nonce)
