"""Per-user Slack bot: draft DMs with interactive buttons and incoming DM messages/thread replies."""
import hashlib
import hmac
import logging
import re
import time
from collections.abc import Mapping

import httpx
from cryptography.fernet import InvalidToken
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import SessionLocal
from app.core.security import decrypt
from app.models import Idea, Post, User
from app.services import ai, posts
from app.services.schedule import format_slot

logger = logging.getLogger(__name__)

SLACK_LINK = re.compile(r"<(https?://[^|>]+)(?:\|[^>]+)?>")
SLACK_ID = re.compile(r"^[UW][A-Z0-9]{6,20}$")


class SlackError(Exception):
    pass


def unwrap_slack_text(text: str) -> str:
    """Convert Slack's <https://url|label> link markup back to plain URLs."""
    return SLACK_LINK.sub(r"\1", text).strip()


def is_configured(user: User) -> bool:
    return bool(user.slack_bot_token_enc and user.slack_signing_secret_enc and user.slack_user_id and user.slack_webhook_token)


def verify_signature(signing_secret: str, headers: Mapping[str, str], body: bytes, now: float | None = None) -> bool:
    """Slack v0 HMAC-SHA256 request verification, rejecting signatures older than 5 minutes."""
    if not signing_secret:
        return False
    norm = {k.lower(): v for k, v in headers.items()}
    ts = norm.get("x-slack-request-timestamp", "")
    sig = norm.get("x-slack-signature", "")
    if not ts.isdigit() or abs((time.time() if now is None else now) - int(ts)) > 300:
        return False
    want = "v0=" + hmac.new(signing_secret.encode(), b"v0:" + ts.encode() + b":" + body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(want, sig)


async def call_slack(bot_token: str, method: str, payload: dict) -> dict:
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.post(
                f"https://slack.com/api/{method}",
                json=payload,
                headers={"Authorization": f"Bearer {bot_token}", "Content-Type": "application/json; charset=utf-8"},
            )
    except httpx.HTTPError as e:
        raise SlackError(f"Slack {method} network error: {e}") from None
    if r.status_code >= 400:
        raise SlackError(f"Slack {method} HTTP {r.status_code}")
    out = r.json()
    if not out.get("ok"):
        raise SlackError(f"Slack {method}: {out.get('error', 'unknown error')}")
    return out


def draft_message(post: Post, tz: str) -> dict:
    """Build a chat.postMessage payload for one draft with Approve / Regenerate / Rewrite / Skip buttons."""
    head = f"Draft #{post.id} for {format_slot(post.slot, tz) if post.slot else 'no slot'}"

    def btn(label: str, action: str, style: str | None = None) -> dict:
        item = {"type": "button", "text": {"type": "plain_text", "text": label}, "action_id": action, "value": str(post.id)}
        if style:
            item["style"] = style
        return item

    return {
        "text": head,
        "blocks": [
            {"type": "header", "text": {"type": "plain_text", "text": head}},
            {"type": "section", "text": {"type": "plain_text", "text": (post.text or "(empty)")[:3000], "emoji": False}},
            {
                "type": "actions",
                "elements": [
                    btn("Approve", "approve", "primary"),
                    btn("Regenerate", "regenerate"),
                    btn("Rewrite with feedback", "feedback"),
                    btn("Skip", "skip", "danger"),
                ],
            },
        ],
    }


def feedback_modal(meta: str) -> dict:
    return {
        "type": "modal",
        "callback_id": "feedback",
        "private_metadata": meta,
        "title": {"type": "plain_text", "text": "Rewrite draft"},
        "submit": {"type": "plain_text", "text": "Rewrite"},
        "close": {"type": "plain_text", "text": "Cancel"},
        "blocks": [
            {
                "type": "input",
                "block_id": "fb",
                "label": {"type": "plain_text", "text": "What should change?"},
                "element": {
                    "type": "plain_text_input",
                    "action_id": "text",
                    "multiline": True,
                    "placeholder": {"type": "plain_text", "text": "shorter, more personal, add a story"},
                },
            }
        ],
    }


async def send_text(user: User, text: str, channel: str | None = None, thread_ts: str | None = None) -> bool:
    if not (user.slack_bot_token_enc and user.slack_user_id):
        return False
    payload = {"channel": channel or user.slack_user_id, "text": text[:39000]}
    if thread_ts:
        payload["thread_ts"] = thread_ts
    try:
        await call_slack(decrypt(user.slack_bot_token_enc), "chat.postMessage", payload)
        return True
    except (SlackError, InvalidToken) as e:
        logger.warning("Slack send failed for user_id=%s: %s", user.id, e)
        return False


async def send_draft(db: AsyncSession, user: User, post: Post, channel: str | None = None) -> bool:
    if not (user.slack_bot_token_enc and user.slack_user_id):
        return False
    payload = {"channel": channel or user.slack_user_id, **draft_message(post, user.timezone)}
    try:
        resp = await call_slack(decrypt(user.slack_bot_token_enc), "chat.postMessage", payload)
        if resp.get("ts"):
            post.slack_channel = resp.get("channel") or payload["channel"]
            post.slack_ts = resp["ts"]
            await db.commit()
        return True
    except (SlackError, InvalidToken) as e:
        logger.warning("Slack draft send failed for user_id=%s post_id=%s: %s", user.id, post.id, e)
        return False


async def _run_post_action(
    db: AsyncSession,
    user: User,
    post_id: int,
    action: str,
    feedback: str = "",
    channel: str | None = None,
    thread_ts: str | None = None,
    preloaded_post: Post | None = None,
) -> None:
    post = preloaded_post
    if post is None:
        post = (
            await db.execute(select(Post).where(Post.id == post_id, Post.user_id == user.id).with_for_update())
        ).scalar_one_or_none()
    if post is None:
        await send_text(user, "Post not found", channel=channel, thread_ts=thread_ts)
        return
    try:
        msg = await posts.act(db, user, post, action, feedback=feedback or None)
        if action == "approve" and post.slot is not None:
            msg = f"Approved for {format_slot(post.slot, user.timezone)}"
    except (posts.ActionError, ai.NoGeminiKey, ai.AIError) as e:
        await db.rollback()
        await db.refresh(user)
        msg = str(e)
    await send_text(user, msg, channel=channel, thread_ts=thread_ts)
    if action == "regenerate" and msg.startswith("Regenerated"):
        await db.refresh(post)
        await send_draft(db, user, post, channel=channel)


async def handle_interaction(
    user_id: int, payload: dict, session_factory: async_sessionmaker[AsyncSession] = SessionLocal
) -> None:
    async with session_factory() as db:
        user = await db.get(User, user_id)
        if not user or not user.slack_bot_token_enc or not user.slack_user_id:
            return
        if (payload.get("user") or {}).get("id") != user.slack_user_id:
            return

        kind = payload.get("type")
        if kind == "block_actions":
            act_item = (payload.get("actions") or [{}])[0]
            do = act_item.get("action_id")
            pid = str(act_item.get("value", ""))
            where = payload.get("container") or {}
            channel = where.get("channel_id")
            ts = where.get("message_ts")
            if not pid.isdigit():
                return
            if do == "feedback":
                trigger_id = payload.get("trigger_id")
                if trigger_id:
                    meta = f"{pid}|{channel or ''}|{ts or ''}"
                    try:
                        await call_slack(
                            decrypt(user.slack_bot_token_enc),
                            "views.open",
                            {"trigger_id": trigger_id, "view": feedback_modal(meta)},
                        )
                    except (SlackError, InvalidToken) as e:
                        logger.warning("Slack views.open failed for user_id=%s: %s", user.id, e)
                return
            if do in ("approve", "regenerate", "skip"):
                await _run_post_action(db, user, int(pid), do, "", channel, ts)
            return

        if kind == "view_submission" and (payload.get("view") or {}).get("callback_id") == "feedback":
            view = payload["view"]
            pid, channel, ts = (view.get("private_metadata", "") + "||").split("|")[:3]
            fb = (((view.get("state") or {}).get("values") or {}).get("fb") or {}).get("text", {}).get("value") or ""
            if pid.isdigit() and fb.strip():
                await _run_post_action(db, user, int(pid), "regenerate", fb.strip(), channel or None, ts or None)


HELP_TEXT = (
    "Quillwork Slack commands:\n"
    "• Send any message -> save as a post idea for upcoming slots\n"
    "• `draft <idea>` -> write a draft now for your next free slot\n"
    "• `ideas` -> list your queued ideas\n"
    "• Reply in a draft's thread -> rewrite that draft with your feedback"
)


async def handle_event(
    user_id: int, payload: dict, session_factory: async_sessionmaker[AsyncSession] = SessionLocal
) -> None:
    event = payload.get("event") or {}
    if event.get("type") != "message" or event.get("channel_type") != "im":
        return
    if event.get("bot_id") or event.get("subtype") is not None:
        return

    async with session_factory() as db:
        user = await db.get(User, user_id)
        if not user or not user.slack_bot_token_enc or not user.slack_user_id:
            return
        if event.get("user") != user.slack_user_id:
            return

        text = unwrap_slack_text(event.get("text") or "")
        channel = event.get("channel")
        thread_ts = event.get("thread_ts")
        if not text or not channel:
            return

        if thread_ts:
            post = (
                await db.execute(
                    select(Post)
                    .where(Post.user_id == user.id, Post.slack_channel == channel, Post.slack_ts == thread_ts)
                    .with_for_update()
                )
            ).scalar_one_or_none()
            if post is None:
                await send_text(
                    user,
                    "Could not find a draft for this thread. Send a message here to save an idea, or `draft <idea>` to draft one now.",
                    channel=channel,
                    thread_ts=thread_ts,
                )
                return
            await _run_post_action(db, user, post.id, "regenerate", text, channel, thread_ts, preloaded_post=post)
            return

        lower = text.lower()
        if lower in ("help", "?"):
            await send_text(user, HELP_TEXT, channel=channel)
            return

        if lower == "ideas":
            rows = list((await db.execute(select(Idea.text).where(Idea.user_id == user.id).order_by(Idea.id))).scalars())
            if not rows:
                await send_text(user, "No queued ideas.", channel=channel)
            else:
                listing = "\n".join(f"{idx}. {item}" for idx, item in enumerate(rows, 1))
                await send_text(user, f"Queued ideas:\n{listing}", channel=channel)
            return

        if lower == "draft" or lower.startswith("draft "):
            idea = text[5:].strip()
            if not idea:
                await send_text(user, "Usage: `draft <your idea>`", channel=channel)
                return
            slot = await posts.next_free_slot(db, user)
            if not slot:
                await send_text(user, "No free slot in the next 30 days: add days or times in Settings.", channel=channel)
                return
            try:
                post = await posts.insert_draft(db, user, slot, idea=idea)
            except (ai.NoGeminiKey, ai.AIError) as e:
                await db.rollback()
                await db.refresh(user)
                await send_text(user, str(e), channel=channel)
                return
            await send_draft(db, user, post, channel=channel)
            return

        n = await posts.queue_ideas(db, user, text)
        if n:
            await send_text(
                user,
                f"Saved {n} idea{'s' if n != 1 else ''} for upcoming slots. Send `draft <idea>` to write one right away.",
                channel=channel,
            )
