"""Slack webhook endpoints: per-user URL token routes signed interactions and DM events."""
import json
import urllib.parse

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import decrypt
from app.models import User
from app.services import slack as svc

router = APIRouter(prefix="/slack", tags=["slack"])


async def _verified_user(webhook_token: str, request: Request, db: AsyncSession) -> tuple[User, bytes]:
    user = (await db.execute(select(User).where(User.slack_webhook_token == webhook_token))).scalar_one_or_none()
    if not user or not user.slack_signing_secret_enc:
        raise HTTPException(401, "Bad Slack signature")
    body = await request.body()
    if not svc.verify_signature(decrypt(user.slack_signing_secret_enc), request.headers, body):
        raise HTTPException(401, "Bad Slack signature")
    return user, body


@router.post("/{webhook_token}/actions")
async def slack_actions(
    webhook_token: str, request: Request, background: BackgroundTasks, db: AsyncSession = Depends(get_db)
):
    user, body = await _verified_user(webhook_token, request, db)
    try:
        payload = json.loads(urllib.parse.parse_qs(body.decode()).get("payload", ["{}"])[0])
    except ValueError:
        raise HTTPException(400, "Bad payload") from None
    background.add_task(svc.handle_interaction, user.id, payload)
    return Response(status_code=200)


@router.post("/{webhook_token}/events")
async def slack_events(
    webhook_token: str, request: Request, background: BackgroundTasks, db: AsyncSession = Depends(get_db)
):
    user, body = await _verified_user(webhook_token, request, db)
    try:
        payload = json.loads(body.decode())
    except ValueError:
        raise HTTPException(400, "Bad payload") from None
    if payload.get("type") == "url_verification":
        return {"challenge": payload.get("challenge", "")}
    if request.headers.get("x-slack-retry-num"):
        return {"ok": True}
    if payload.get("type") == "event_callback":
        background.add_task(svc.handle_event, user.id, payload)
    return {"ok": True}
