"""Email alerts through Resend's HTTP API. Off unless RESEND_API_KEY and EMAIL_FROM are set; never raises."""
import logging

import httpx

from app.core.config import get_settings
from app.models import User

logger = logging.getLogger(__name__)


def configured() -> bool:
    s = get_settings()
    return bool(s.resend_api_key and s.email_from)


async def _post(payload: dict) -> httpx.Response:
    async with httpx.AsyncClient(timeout=15) as client:
        return await client.post("https://api.resend.com/emails", json=payload,
                                 headers={"Authorization": f"Bearer {get_settings().resend_api_key}"})


async def send(user: User, subject: str, body: str, path: str = "/") -> bool:
    """Email the user if alerts are set up and they haven't turned them off. A failure is logged, never raised:
    an alert must not break drafting or publishing."""
    if not (configured() and user.email and user.email_alerts):
        return False
    link = get_settings().public_url.rstrip("/") + path
    try:
        r = await _post({"from": get_settings().email_from, "to": [user.email], "subject": subject,
                         "text": f"{body}\n\nOpen Quillwork: {link}\n\nTurn these emails off in Settings, Account & security."})
    except httpx.HTTPError as e:
        logger.warning("Email to user_id=%s failed: %s", user.id, e)
        return False
    if r.status_code >= 400:
        logger.warning("Email to user_id=%s failed: HTTP %s %s", user.id, r.status_code, r.text[:200])
        return False
    return True
