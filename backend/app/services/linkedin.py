"""Publishing to LinkedIn with the user's own connection."""
import os
import urllib.parse
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

from app.core.security import decrypt
from app.models import LinkedInConnection
from app.services.writing import to_little_text


class LinkedInError(Exception):
    pass


def api_version() -> str:
    # shortcut: LinkedIn versions are YYYYMM and retired after ~1 year; 2 months back is safe. Set LINKEDIN_VERSION if it breaks.
    return os.environ.get("LINKEDIN_VERSION") or (datetime.now(UTC).replace(day=1) - timedelta(days=45)).strftime("%Y%m")


def _headers(conn: LinkedInConnection) -> dict:
    if conn.expires_at <= datetime.now(UTC):
        raise LinkedInError("LinkedIn connection expired: reconnect LinkedIn in Settings")
    return {"Authorization": f"Bearer {decrypt(conn.access_token_enc)}", "LinkedIn-Version": api_version(),
            "X-Restli-Protocol-Version": "2.0.0"}


async def _check(r: httpx.Response, what: str) -> None:
    if r.status_code >= 400:
        raise LinkedInError(f"LinkedIn {what} {r.status_code}: {r.text[:300]}")


async def publish(conn: LinkedInConnection | None, text: str | None, image: Path | None = None) -> str:
    """Posts publicly to the member's feed; returns the post URN."""
    if not conn:
        raise LinkedInError("Connect LinkedIn in Settings first")
    if not text or not text.strip():
        raise LinkedInError("Post text is empty")
    headers = _headers(conn)
    body = {"author": f"urn:li:person:{conn.sub}", "commentary": to_little_text(text), "visibility": "PUBLIC",
            "distribution": {"feedDistribution": "MAIN_FEED", "targetEntities": [], "thirdPartyDistributionChannels": []},
            "lifecycleState": "PUBLISHED", "isReshareDisabledByAuthor": False}
    image_bytes = None
    if image:
        try:
            image_bytes = image.read_bytes()
        except OSError:
            raise LinkedInError("Post image could not be read") from None
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            if image_bytes is not None:
                r = await client.post("https://api.linkedin.com/rest/images?action=initializeUpload", headers=headers,
                                      json={"initializeUploadRequest": {"owner": f"urn:li:person:{conn.sub}"}})
                await _check(r, "image init")
                up = r.json()["value"]
                await _check(await client.put(up["uploadUrl"], content=image_bytes,
                                              headers={"Authorization": headers["Authorization"], "Content-Type": "application/octet-stream"}), "image upload")
                body["content"] = {"media": {"id": up["image"], "altText": text.split("\n")[0][:120]}}
            r = await client.post("https://api.linkedin.com/rest/posts", headers=headers, json=body)
            await _check(r, "post")
    except httpx.HTTPError as e:
        raise LinkedInError(f"LinkedIn request failed: {e}") from None
    return r.headers.get("x-restli-id", "")


async def comment(conn: LinkedInConnection, post_urn: str, text: str) -> None:
    """Add a comment from the member to their own post (the 'link in first comment' option)."""
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.post(f"https://api.linkedin.com/rest/socialActions/{urllib.parse.quote(post_urn, safe='')}/comments",
                                  headers=_headers(conn),
                                  json={"actor": f"urn:li:person:{conn.sub}", "object": post_urn, "message": {"text": text}})
            await _check(r, "comment")
    except httpx.HTTPError as e:
        raise LinkedInError(f"LinkedIn request failed: {e}") from None
