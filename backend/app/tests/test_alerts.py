"""Email alerts, the LinkedIn expiry warning, and links posted as the first comment (Resend and LinkedIn faked)."""
from datetime import UTC, datetime, timedelta

import pytest

from app.core.config import get_settings
from app.core.security import encrypt
from app.models import LinkedInConnection, Post, Profile, User
from app.services import email, linkedin, posts, scheduler
from app.tests.conftest import ORIGIN, signed_in


@pytest.fixture
def mail(monkeypatch):
    sent = []

    async def post(payload):
        sent.append(payload)
        return type("R", (), {"status_code": 200, "text": ""})()
    monkeypatch.setattr(get_settings(), "resend_api_key", "re_test")
    monkeypatch.setattr(get_settings(), "email_from", "Quillwork <alerts@example.com>")
    monkeypatch.setattr(email, "_post", post)
    return sent


async def user_with(db, email_addr="ann@example.com", alerts=True, expires_in=timedelta(days=30), link_in_comment=False):
    u = User(name="Ann", email=email_addr, email_alerts=alerts, timezone="Asia/Kolkata", gemini_key_enc=encrypt("k"),
             profile=Profile(about="x", topics=["APIs"], days=["Tue"], times=["10:30"], link_in_comment=link_in_comment))
    db.add(u)
    await db.flush()
    db.add(LinkedInConnection(user_id=u.id, sub="s", name="Ann", access_token_enc=encrypt("t"), expires_at=datetime.now(UTC) + expires_in))
    await db.commit()
    return u


async def test_email_only_when_configured_addressed_and_wanted(db, mail, monkeypatch):
    assert await email.send(await user_with(db), "Hi", "body", "/calendar")
    assert mail[0]["to"] == ["ann@example.com"] and mail[0]["from"] == "Quillwork <alerts@example.com>"
    assert "http://localhost:5173/calendar" in mail[0]["text"] and "Turn these emails off" in mail[0]["text"]
    assert not await email.send(await user_with(db, email_addr="b@example.com", alerts=False), "Hi", "b")
    assert not await email.send(await user_with(db, email_addr=None), "Hi", "b")
    monkeypatch.setattr(get_settings(), "resend_api_key", "")
    assert not await email.send(await user_with(db, email_addr="c@example.com"), "Hi", "b") and len(mail) == 1


async def test_email_failure_is_swallowed(db, mail, monkeypatch):
    async def boom(payload):
        return type("R", (), {"status_code": 422, "text": "domain not verified"})()
    monkeypatch.setattr(email, "_post", boom)
    assert await email.send(await user_with(db), "Hi", "b") is False


async def test_expiry_warning_once_per_connection(db, mail):
    u = await user_with(db, expires_in=timedelta(days=3))
    await user_with(db, email_addr="later@example.com", expires_in=timedelta(days=20))
    now = datetime.now(UTC)
    assert (await scheduler.tick(now=now)).warned == 1
    assert len(mail) == 1 and mail[0]["to"] == ["ann@example.com"] and "expires in" in mail[0]["text"]
    assert (await scheduler.tick(now=now)).warned == 0 and len(mail) == 1  # not again
    conn = await db.get(LinkedInConnection, u.id)
    await db.refresh(conn)
    conn.expires_at = now + timedelta(days=5)  # as if the user reconnected and got a new token... that is also close
    await db.commit()
    assert (await scheduler.tick(now=now)).warned == 1


async def test_scheduler_emails_new_draft_and_failed_publish(db, mail, monkeypatch):
    async def generate(user, model, system, prompt):
        return "A fresh draft"
    monkeypatch.setattr(posts.ai, "generate", generate)

    async def fail(conn, text, image=None):
        raise linkedin.LinkedInError("LinkedIn post 401: token revoked")
    monkeypatch.setattr(linkedin, "publish", fail)
    u = await user_with(db)
    await db.refresh(u.profile)
    u.profile.auto_suggest_ideas = False
    db.add(Post(user_id=u.id, slot=datetime.now(UTC) - timedelta(minutes=5), status="approved", text="Due now"))
    await db.commit()
    res = await scheduler.tick(now=datetime.now(UTC))
    subjects = [m["subject"] for m in mail]
    assert res.failed == 1 and "A LinkedIn post failed to publish" in subjects and any("token revoked" in m["text"] for m in mail)


async def test_link_moves_to_first_comment(db, monkeypatch):
    calls = []

    async def publish(conn, text, image=None):
        calls.append(("post", text))
        return "urn:li:share:9"

    async def comment(conn, urn, text):
        calls.append(("comment", urn, text))
    monkeypatch.setattr(linkedin, "publish", publish)
    monkeypatch.setattr(linkedin, "comment", comment)
    u = await user_with(db, link_in_comment=True)
    p = Post(user_id=u.id, status="approved", text="Read our write-up:\nhttps://example.com/post?a=1.\n\n#APIs")
    db.add(p)
    await db.commit()
    assert await posts.publish(db, u, p) == "Published to LinkedIn, link in the first comment"
    assert calls == [("post", "Read our write-up:\n\n#APIs"), ("comment", "urn:li:share:9", "https://example.com/post?a=1")]
    assert p.status == "published" and p.error is None and "example.com" in p.text  # our copy keeps the link


async def test_comment_failure_keeps_post_published(db, monkeypatch):
    async def publish(conn, text, image=None):
        return "urn:li:share:9"

    async def comment(conn, urn, text):
        raise linkedin.LinkedInError("LinkedIn comment 403: not allowed")
    monkeypatch.setattr(linkedin, "publish", publish)
    monkeypatch.setattr(linkedin, "comment", comment)
    u = await user_with(db, link_in_comment=True)
    p = Post(user_id=u.id, status="approved", text="See https://example.com")
    db.add(p)
    await db.commit()
    msg = await posts.publish(db, u, p)
    assert p.status == "published" and "link comment failed" in p.error and "403" in msg


def test_split_links():
    assert posts.split_links("No links here") == ("No links here", None)
    assert posts.split_links("https://only.example") == ("https://only.example", None)  # nothing left to post: keep it
    assert posts.split_links("A https://a.example and https://a.example then https://b.example!") == (
        "A and then", "https://a.example\nhttps://b.example")


async def test_setting_off_posts_link_in_body(db, monkeypatch):
    seen = []

    async def publish(conn, text, image=None):
        seen.append(text)
        return "urn:li:share:1"
    monkeypatch.setattr(linkedin, "publish", publish)
    u = await user_with(db)
    p = Post(user_id=u.id, status="approved", text="See https://example.com")
    db.add(p)
    await db.commit()
    await posts.publish(db, u, p)
    assert seen == ["See https://example.com"]


async def test_account_email_alerts_toggle(client, db):
    u = await user_with(db)
    signed_in(client, u)
    me = (await client.get("/api/v1/account")).json()
    assert me["email_alerts"] is True and me["email_alerts_available"] is False
    assert (await client.patch("/api/v1/account", json={"email_alerts": False}, headers=ORIGIN)).json()["email_alerts"] is False
    await db.refresh(u)
    assert u.email_alerts is False
