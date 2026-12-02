"""Per-user Slack settings, webhook signature verification, interactive actions, and DM messaging tests."""
import hashlib
import hmac
import json
import time
import urllib.parse
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.core.security import decrypt, encrypt
from app.models import Feedback, Idea, Post, Profile, User
from app.services import ai, slack
from app.tests.conftest import ORIGIN, signed_in

BOT_TOKEN = "xoxb-1234567890-1234567890123-abcdef123456"
SIGNING_SECRET = "slack-signing-secret-123456"


def slack_headers(secret: str, body: bytes, ts: int | None = None) -> dict[str, str]:
    ts = int(time.time()) if ts is None else ts
    sig = "v0=" + hmac.new(secret.encode(), b"v0:" + str(ts).encode() + b":" + body, hashlib.sha256).hexdigest()
    return {"x-slack-request-timestamp": str(ts), "x-slack-signature": sig}


@pytest.fixture
def fake_slack_api(monkeypatch):
    calls = []

    async def call_slack(bot_token, method, payload):
        calls.append({"token": bot_token, "method": method, "payload": payload})
        if method == "chat.postMessage":
            return {"ok": True, "channel": payload["channel"], "ts": f"1700000000.{len(calls)}"}
        return {"ok": True}

    monkeypatch.setattr(slack, "call_slack", call_slack)
    return calls


@pytest.fixture
def fake_ai(monkeypatch):
    calls = []

    async def generate(user, model, system, prompt):
        calls.append({"user_id": user.id, "system": system, "prompt": prompt})
        return f"Slack AI draft #{len(calls)}"

    monkeypatch.setattr(ai, "generate", generate)
    return calls


@pytest.fixture
async def slack_user(db):
    async def make(name="Ann", slack_id="U12345678", webhook_tok="tok-ann", gemini=True) -> User:
        u = User(
            name=name,
            timezone="Asia/Kolkata",
            gemini_key_enc=encrypt(f"AIza-key-{name}") if gemini else None,
            slack_bot_token_enc=encrypt(BOT_TOKEN),
            slack_signing_secret_enc=encrypt(SIGNING_SECRET),
            slack_user_id=slack_id,
            slack_webhook_token=webhook_tok,
            profile=Profile(about="Engineer", voice="plain", topics=["APIs"], days=["Tue", "Fri"], times=["10:30"]),
        )
        db.add(u)
        await db.commit()
        return u

    return make


def test_verify_signature():
    body = b'{"type":"url_verification"}'
    now = 1_700_000_000
    hdrs = slack_headers(SIGNING_SECRET, body, ts=now)
    assert slack.verify_signature(SIGNING_SECRET, hdrs, body, now=now + 60)
    assert not slack.verify_signature(SIGNING_SECRET, hdrs, body + b"x", now=now + 60)
    assert not slack.verify_signature(SIGNING_SECRET, hdrs, body, now=now + 301)
    assert not slack.verify_signature("", hdrs, body, now=now)


async def test_slack_settings_api_encrypts_and_masks(client, make_user, db):
    u = await make_user()
    signed_in(client, u)

    bad = await client.put("/api/v1/account/slack", json={"bot_token": "bad", "signing_secret": "short", "slack_user_id": "bad"})
    assert bad.status_code == 403  # needs Origin

    for body in (
        {"bot_token": "xoxp-not-bot-token-123456", "signing_secret": SIGNING_SECRET, "slack_user_id": "U12345678"},
        {"bot_token": BOT_TOKEN, "signing_secret": "short", "slack_user_id": "U12345678"},
        {"bot_token": BOT_TOKEN, "signing_secret": SIGNING_SECRET, "slack_user_id": "notanid"},
        {"slack_user_id": "U12345678"},  # missing token & secret on initial setup
    ):
        assert (await client.put("/api/v1/account/slack", json=body, headers=ORIGIN)).status_code == 422

    r = await client.put(
        "/api/v1/account/slack",
        json={"bot_token": BOT_TOKEN, "signing_secret": SIGNING_SECRET, "slack_user_id": "u12345678"},
        headers=ORIGIN,
    )
    assert r.status_code == 200
    me = r.json()
    assert me["slack_connected"] is True
    assert me["slack_user_id"] == "U12345678"
    assert me["slack_token_hint"] == BOT_TOKEN[-4:]
    assert me["slack_secret_hint"] == SIGNING_SECRET[-4:]
    assert BOT_TOKEN not in r.text and SIGNING_SECRET not in r.text
    assert me["slack_actions_url"].startswith("http://localhost:5173/api/v1/slack/")
    assert me["slack_actions_url"].endswith("/actions")
    assert me["slack_events_url"].endswith("/events")

    await db.refresh(u)
    assert decrypt(u.slack_bot_token_enc) == BOT_TOKEN
    assert decrypt(u.slack_signing_secret_enc) == SIGNING_SECRET

    # Can update member ID without re-entering secrets
    r2 = await client.put("/api/v1/account/slack", json={"slack_user_id": "U87654321"}, headers=ORIGIN)
    assert r2.status_code == 200 and r2.json()["slack_user_id"] == "U87654321"
    assert r2.json()["slack_actions_url"] == me["slack_actions_url"]

    assert (await client.delete("/api/v1/account/slack", headers=ORIGIN)).status_code == 204
    me_after = (await client.get("/api/v1/account")).json()
    assert me_after["slack_connected"] is False and me_after["slack_actions_url"] is None


async def test_slack_url_verification_and_signature_enforcement(client, slack_user):
    u = await slack_user()
    body = json.dumps({"type": "url_verification", "challenge": "abc-123"}).encode()

    assert (await client.post(f"/api/v1/slack/{u.slack_webhook_token}/events", content=body)).status_code == 401
    assert (await client.post("/api/v1/slack/unknown-token/events", content=body, headers=slack_headers(SIGNING_SECRET, body))).status_code == 401

    r = await client.post(f"/api/v1/slack/{u.slack_webhook_token}/events", content=body, headers=slack_headers(SIGNING_SECRET, body))
    assert r.status_code == 200 and r.json() == {"challenge": "abc-123"}


async def test_slack_interactions_and_tenant_isolation(client, db, slack_user, fake_slack_api, fake_ai):
    ann = await slack_user("Ann", slack_id="U11111111", webhook_tok="tok-ann")
    bob = await slack_user("Bob", slack_id="U22222222", webhook_tok="tok-bob")

    slot_ok = datetime(2099, 1, 1, 5, 0, tzinfo=UTC)
    slot_ph = datetime(2099, 1, 2, 5, 0, tzinfo=UTC)
    p_ok = Post(user_id=ann.id, slot=slot_ok, text="Hello world", status="draft")
    p_ph = Post(user_id=ann.id, slot=slot_ph, text="Saved [X ms]", status="draft")
    db.add_all([p_ok, p_ph])
    await db.commit()

    async def post_action(webhook_tok: str, payload: dict):
        body = ("payload=" + urllib.parse.quote(json.dumps(payload))).encode()
        return await client.post(
            f"/api/v1/slack/{webhook_tok}/actions",
            content=body,
            headers={**slack_headers(SIGNING_SECRET, body), "content-type": "application/x-www-form-urlencoded"},
        )

    # Wrong Slack user in Ann's workspace is ignored
    r = await post_action(
        ann.slack_webhook_token,
        {"type": "block_actions", "user": {"id": "U99999999"}, "container": {"channel_id": "D1", "message_ts": "11.1"}, "actions": [{"action_id": "approve", "value": str(p_ok.id)}]},
    )
    assert r.status_code == 200 and fake_slack_api == []

    # Bob's webhook cannot touch Ann's post (cross-tenant isolation)
    r = await post_action(
        bob.slack_webhook_token,
        {"type": "block_actions", "user": {"id": bob.slack_user_id}, "container": {"channel_id": "D2", "message_ts": "22.2"}, "actions": [{"action_id": "approve", "value": str(p_ok.id)}]},
    )
    assert r.status_code == 200 and fake_slack_api[-1]["payload"]["text"] == "Post not found"

    # Ann approves her valid draft
    r = await post_action(
        ann.slack_webhook_token,
        {"type": "block_actions", "user": {"id": ann.slack_user_id}, "container": {"channel_id": "D1", "message_ts": "11.1"}, "actions": [{"action_id": "approve", "value": str(p_ok.id)}]},
    )
    assert r.status_code == 200 and fake_slack_api[-1]["payload"]["text"].startswith("Approved for")

    # Placeholder blocks approve
    await post_action(
        ann.slack_webhook_token,
        {"type": "block_actions", "user": {"id": ann.slack_user_id}, "container": {"channel_id": "D1", "message_ts": "11.2"}, "actions": [{"action_id": "approve", "value": str(p_ph.id)}]},
    )
    assert "placeholder [X ms]" in fake_slack_api[-1]["payload"]["text"]

    # Feedback button opens modal; modal submission regenerates & sends new draft message
    await post_action(
        ann.slack_webhook_token,
        {"type": "block_actions", "user": {"id": ann.slack_user_id}, "trigger_id": "T1", "container": {"channel_id": "D1", "message_ts": "11.2"}, "actions": [{"action_id": "feedback", "value": str(p_ph.id)}]},
    )
    assert fake_slack_api[-1]["method"] == "views.open"
    meta = fake_slack_api[-1]["payload"]["view"]["private_metadata"]
    assert meta == f"{p_ph.id}|D1|11.2"

    await post_action(
        ann.slack_webhook_token,
        {"type": "view_submission", "user": {"id": ann.slack_user_id}, "view": {"callback_id": "feedback", "private_metadata": meta, "state": {"values": {"fb": {"text": {"value": "make it crisp"}}}}}},
    )
    assert fake_slack_api[-2]["payload"]["text"] == "Regenerated (feedback remembered)"
    assert fake_slack_api[-1]["payload"]["text"].startswith(f"Draft #{p_ph.id}")

    await db.refresh(p_ok)
    await db.refresh(p_ph)
    assert p_ok.status == "approved"
    assert p_ph.status == "draft" and p_ph.text == "Slack AI draft #1" and p_ph.slack_ts is not None
    assert (await db.execute(select(Feedback).where(Feedback.user_id == ann.id))).scalar_one().text == "make it crisp"


async def test_slack_dm_messages_and_thread_replies(client, db, slack_user, fake_slack_api, fake_ai):
    ann = await slack_user("Ann", slack_id="U11111111", webhook_tok="tok-ann")

    async def send_dm(event: dict, retry: str | None = None):
        body = json.dumps({"type": "event_callback", "event": event}).encode()
        hdrs = {**slack_headers(SIGNING_SECRET, body), "content-type": "application/json"}
        if retry:
            hdrs["x-slack-retry-num"] = retry
        return await client.post(f"/api/v1/slack/{ann.slack_webhook_token}/events", content=body, headers=hdrs)

    # Ignore bot messages, subtypes, other users, and Slack retries
    await send_dm({"type": "message", "channel_type": "im", "channel": "D1", "user": ann.slack_user_id, "text": "echo", "bot_id": "B1"})
    await send_dm({"type": "message", "channel_type": "im", "channel": "D1", "user": ann.slack_user_id, "text": "edit", "subtype": "message_changed"})
    await send_dm({"type": "message", "channel_type": "im", "channel": "D1", "user": "U99999999", "text": "stranger"})
    await send_dm({"type": "message", "channel_type": "im", "channel": "D1", "user": ann.slack_user_id, "text": "retry"}, retry="1")
    assert fake_slack_api == []

    # help
    await send_dm({"type": "message", "channel_type": "im", "channel": "D1", "user": ann.slack_user_id, "text": "help"})
    assert "draft <idea>" in fake_slack_api[-1]["payload"]["text"]

    # Plain DM queues idea and unwraps Slack link formatting
    await send_dm({"type": "message", "channel_type": "im", "channel": "D1", "user": ann.slack_user_id, "text": "Read <https://example.com/post|example.com/post>"})
    assert "Saved 1 idea" in fake_slack_api[-1]["payload"]["text"]

    # ideas lists queued ideas
    await send_dm({"type": "message", "channel_type": "im", "channel": "D1", "user": ann.slack_user_id, "text": "ideas"})
    assert "1. Read https://example.com/post" in fake_slack_api[-1]["payload"]["text"]

    # draft <idea> creates a draft and sends interactive DM recording slack_channel + slack_ts
    await send_dm({"type": "message", "channel_type": "im", "channel": "D1", "user": ann.slack_user_id, "text": "draft Why queues help"})
    draft_post = (await db.execute(select(Post).where(Post.user_id == ann.id))).scalar_one()
    assert draft_post.idea == "Why queues help"
    assert draft_post.slack_channel == "D1" and draft_post.slack_ts is not None
    assert "blocks" in fake_slack_api[-1]["payload"]

    # Reply in that draft's thread regenerates it with the reply text as feedback
    old_ts = draft_post.slack_ts
    await send_dm({"type": "message", "channel_type": "im", "channel": "D1", "thread_ts": old_ts, "user": ann.slack_user_id, "text": "add a concrete example"})
    await db.refresh(draft_post)
    assert draft_post.text == "Slack AI draft #2"
    assert draft_post.slack_ts != old_ts
    assert "add a concrete example" in fake_ai[-1]["prompt"]
    assert fake_slack_api[-2]["payload"]["thread_ts"] == old_ts
    assert fake_slack_api[-2]["payload"]["text"] == "Regenerated (feedback remembered)"
    assert "blocks" in fake_slack_api[-1]["payload"]

    # Reply in an unknown thread gives a helpful notice
    await send_dm({"type": "message", "channel_type": "im", "channel": "D1", "thread_ts": "999.999", "user": ann.slack_user_id, "text": "hello"})
    assert "Could not find a draft" in fake_slack_api[-1]["payload"]["text"]
    assert (await db.execute(select(Idea).where(Idea.user_id == ann.id))).scalar_one().text == "Read https://example.com/post"


async def test_scheduler_notifies_slack_on_draft_publish_and_reminder(db, slack_user, fake_slack_api, fake_ai, monkeypatch):
    from app.services import linkedin, scheduler

    sent_li = []

    async def fake_publish(conn, text_body, image=None):
        sent_li.append((conn.user_id, text_body))
        return "urn:li:share:99"

    monkeypatch.setattr(linkedin, "publish", fake_publish)
    from app.models import LinkedInConnection

    ann = await slack_user("Ann", slack_id="U11111111", webhook_tok="tok-ann")
    db.add(LinkedInConnection(user_id=ann.id, sub="sub-ann", name="Ann", access_token_enc=encrypt("t"), expires_at=datetime.now(UTC) + timedelta(days=30)))
    now = datetime(2026, 12, 1, 1, 0, tzinfo=UTC)  # Tue 06:30 IST (upcoming Tue 05:00 UTC)
    p_due = Post(user_id=ann.id, slot=now - timedelta(minutes=10), status="approved", text="Ready post")
    p_remind = Post(user_id=ann.id, slot=now - timedelta(hours=3), status="published", text="Live post", published_at=now - timedelta(hours=2), reminded=False)
    db.add_all([p_due, p_remind])
    await db.commit()

    res = await scheduler.tick(now=now)
    assert res == scheduler.TickResult(drafted=1, published=1, reminded=1)
    await db.refresh(p_remind)
    assert p_remind.reminded is True

    texts = [c["payload"]["text"] for c in fake_slack_api]
    assert any(t.startswith("Draft #") for t in texts)
    assert "Published to LinkedIn" in texts
    assert any("live for an hour" in t for t in texts)
