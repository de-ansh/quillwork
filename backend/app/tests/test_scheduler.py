"""Multi-user scheduler tests against Postgres with faked Gemini and LinkedIn."""
import asyncio
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.core.database import SessionLocal, engine
from app.core.security import encrypt
from app.main import app, lifespan
from app.models import Idea, LinkedInConnection, Post, Profile, User
from app.services import ai, linkedin, posts, scheduler

PROFILE = {"about": "Backend engineer", "voice": "plain", "topics": ["APIs", "Teams"], "days": ["Tue", "Fri"], "times": ["10:30"]}


@pytest.fixture
def fake_ai(monkeypatch):
    calls = []

    async def generate(user, model, system, prompt):
        calls.append({"user_id": user.id, "system": system, "prompt": prompt})
        return f"Draft #{len(calls)} for user {user.id}"

    monkeypatch.setattr(ai, "generate", generate)
    return calls


@pytest.fixture
def fake_linkedin(monkeypatch):
    sent = []

    async def publish(conn, text_body, image=None):
        if not conn:
            raise linkedin.LinkedInError("Connect LinkedIn in Settings first")
        sent.append((conn.user_id, text_body, image))
        return f"urn:li:share:{len(sent)}"

    monkeypatch.setattr(linkedin, "publish", publish)
    return sent


@pytest.fixture
async def make_ready_user(db):
    async def make(
        name="Ann",
        timezone="Asia/Kolkata",
        gemini=True,
        connected=True,
        expired=False,
        profile_overrides=None,
    ) -> User:
        pdata = {**PROFILE, **(profile_overrides or {})}
        u = User(
            name=name,
            timezone=timezone,
            gemini_key_enc=encrypt(f"AIza-key-{name}") if gemini else None,
            profile=Profile(**pdata),
        )
        db.add(u)
        await db.flush()
        if connected:
            delta = timedelta(days=-1) if expired else timedelta(days=30)
            db.add(
                LinkedInConnection(
                    user_id=u.id,
                    sub=f"sub-{name}",
                    name=name,
                    access_token_enc=encrypt("tok"),
                    expires_at=datetime.now(UTC) + delta,
                )
            )
        await db.commit()
        return u

    return make


async def test_drafts_per_user_timezone_and_is_idempotent(db, make_ready_user, fake_ai):
    # Tue 2026-12-01 01:00 UTC = 06:30 IST (Tue) and Mon 20:00 EST
    now = datetime(2026, 12, 1, 1, 0, tzinfo=UTC)
    ist_user = await make_ready_user("Ann", timezone="Asia/Kolkata")
    ny_user = await make_ready_user("Bob", timezone="America/New_York", profile_overrides={"days": ["Tue"], "times": ["10:30"]})

    res = await scheduler.tick(now=now)
    assert res == scheduler.TickResult(drafted=2)

    ist_posts = list((await db.execute(select(Post).where(Post.user_id == ist_user.id))).scalars())
    ny_posts = list((await db.execute(select(Post).where(Post.user_id == ny_user.id))).scalars())
    assert len(ist_posts) == 1 and ist_posts[0].slot == datetime(2026, 12, 1, 5, 0, tzinfo=UTC)  # 10:30 IST
    assert len(ny_posts) == 1 and ny_posts[0].slot == datetime(2026, 12, 1, 15, 30, tzinfo=UTC)  # 10:30 EST

    # Second tick at same time does not duplicate drafts
    assert await scheduler.tick(now=now) == scheduler.TickResult()

    # Skipped slot is never re-drafted
    ist_posts[0].status = "skipped"
    await db.commit()
    assert await scheduler.tick(now=now) == scheduler.TickResult()


async def test_draft_consumes_queued_idea_then_rotates_topics(db, make_ready_user, fake_ai):
    now = datetime(2026, 12, 1, 1, 0, tzinfo=UTC)  # Tue 06:30 IST
    user = await make_ready_user(
        "Ann",
        timezone="Asia/Kolkata",
        profile_overrides={"days": ["Tue", "Wed"], "times": ["10:30"], "draft_hours_ahead": 48, "auto_suggest_ideas": False},
    )
    db.add(Idea(user_id=user.id, text="First queued idea"))
    await db.commit()

    res = await scheduler.tick(now=now)
    assert res == scheduler.TickResult(drafted=2)

    user_posts = list((await db.execute(select(Post).where(Post.user_id == user.id).order_by(Post.slot))).scalars())
    assert [p.idea for p in user_posts] == ["First queued idea", None]
    assert user_posts[1].topic == "APIs"
    assert (await db.execute(select(Idea).where(Idea.user_id == user.id))).scalars().all() == []


async def test_draft_skips_unready_users_and_isolates_ai_failures(db, make_ready_user, monkeypatch):
    now = datetime(2026, 12, 1, 1, 0, tzinfo=UTC)
    failing = await make_ready_user("Failing", timezone="Asia/Kolkata")
    db.add(Idea(user_id=failing.id, text="Keep this idea on failure"))
    no_key = await make_ready_user("NoKey", gemini=False)
    no_schedule = await make_ready_user("NoSched", profile_overrides={"days": [], "times": []})
    no_topics = await make_ready_user("NoTopics", profile_overrides={"topics": []})
    bad_tz = await make_ready_user("BadTz", timezone="Not/A_Zone")
    healthy = await make_ready_user("Healthy", timezone="Asia/Kolkata")
    await db.commit()

    async def flaky_generate(user, model, system, prompt):
        if user.id == failing.id:
            raise ai.AIError("Gemini quota exceeded")
        return f"Healthy draft for {user.id}"

    monkeypatch.setattr(ai, "generate", flaky_generate)

    res = await scheduler.tick(now=now)
    assert res == scheduler.TickResult(drafted=1)

    assert (await db.execute(select(Post).where(Post.user_id == healthy.id))).scalar_one().text == f"Healthy draft for {healthy.id}"
    for skipped_user in (failing, no_key, no_schedule, no_topics, bad_tz):
        assert (await db.execute(select(Post).where(Post.user_id == skipped_user.id))).scalars().all() == []
    # Queued idea was NOT deleted when AI generation failed
    assert (await db.execute(select(Idea).where(Idea.user_id == failing.id))).scalar_one().text == "Keep this idea on failure"


async def test_draft_handles_unique_slot_race(db, make_ready_user, monkeypatch):
    now = datetime(2026, 12, 1, 1, 0, tzinfo=UTC)
    user = await make_ready_user(
        "Ann",
        timezone="Asia/Kolkata",
        profile_overrides={"days": ["Tue", "Wed"], "times": ["10:30"], "draft_hours_ahead": 48},
    )
    real_insert = posts.insert_draft
    calls = 0

    async def racing_insert(sess, u, slot, idea=None):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise IntegrityError("INSERT INTO posts ...", {}, Exception("duplicate key"))
        return await real_insert(sess, u, slot, idea=idea)

    async def fake_generate(u, model, system, prompt):
        return "Second slot draft"

    monkeypatch.setattr(posts, "insert_draft", racing_insert)
    monkeypatch.setattr(ai, "generate", fake_generate)
    res = await scheduler.tick(now=now)
    assert res == scheduler.TickResult(drafted=1)
    drafted = (await db.execute(select(Post).where(Post.user_id == user.id))).scalar_one()
    assert drafted.text == "Second slot draft"


async def test_publishes_due_approved_posts_and_handles_grace_and_missed(db, make_ready_user, fake_linkedin):
    now = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    ann = await make_ready_user("Ann", timezone="Asia/Kolkata", profile_overrides={"days": [], "times": []})
    bob = await make_ready_user("Bob", timezone="America/New_York", connected=False, profile_overrides={"days": [], "times": []})

    p_due = Post(user_id=ann.id, slot=now - timedelta(minutes=30), status="approved", text="Due post")
    p_future = Post(user_id=ann.id, slot=now + timedelta(hours=2), status="approved", text="Future post")
    p_stale = Post(user_id=ann.id, slot=now - timedelta(hours=7), status="approved", text="Too late")
    p_missed = Post(user_id=ann.id, slot=now - timedelta(minutes=5), status="draft", text="Unapproved past")
    p_future_draft = Post(user_id=ann.id, slot=now + timedelta(hours=4), status="draft", text="Unapproved future")
    p_no_li = Post(user_id=bob.id, slot=now - timedelta(minutes=10), status="approved", text="No LinkedIn")
    db.add_all([p_due, p_future, p_stale, p_missed, p_future_draft, p_no_li])
    await db.commit()

    res = await scheduler.tick(now=now)
    assert res == scheduler.TickResult(published=1, failed=2, missed=1)

    for p in (p_due, p_future, p_stale, p_missed, p_future_draft, p_no_li):
        await db.refresh(p)

    assert p_due.status == "published" and p_due.linkedin_id == "urn:li:share:1" and p_due.published_at is not None
    assert p_future.status == "approved"
    assert p_stale.status == "failed" and "08:30" in (p_stale.error or "") and "Post now or Skip" in (p_stale.error or "")
    assert p_missed.status == "missed"
    assert p_future_draft.status == "draft"
    assert p_no_li.status == "failed" and "Connect LinkedIn" in (p_no_li.error or "")
    assert len(fake_linkedin) == 1


async def test_linkedin_network_and_missing_image_errors_mark_post_failed(db, make_ready_user, monkeypatch, tmp_path):
    monkeypatch.setattr(get_settings(), "data_dir", str(tmp_path))
    now = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    ann = await make_ready_user("Ann", profile_overrides={"days": [], "times": []})
    bob = await make_ready_user("Bob", profile_overrides={"days": [], "times": []})

    p_missing_img = Post(user_id=ann.id, slot=now, status="approved", text="With deleted img", image="gone.png")
    p_net_err = Post(user_id=bob.id, slot=now, status="approved", text="Network fails")
    db.add_all([p_missing_img, p_net_err])
    await db.commit()

    class FailingAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, *args, **kwargs):
            raise httpx.ConnectError("connection reset")

    monkeypatch.setattr(linkedin.httpx, "AsyncClient", FailingAsyncClient)

    res = await scheduler.tick(now=now)
    assert res == scheduler.TickResult(failed=2)

    await db.refresh(p_missing_img)
    await db.refresh(p_net_err)
    assert p_missing_img.status == "failed" and "image" in (p_missing_img.error or "").lower()
    assert p_net_err.status == "failed" and "LinkedIn request failed" in (p_net_err.error or "")


async def test_scheduler_skips_rows_locked_by_concurrent_api_edit(db, make_ready_user, fake_linkedin):
    now = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    ann = await make_ready_user("Ann", profile_overrides={"days": [], "times": []})
    p_approved = Post(user_id=ann.id, slot=now - timedelta(minutes=1), status="approved", text="Locked approved")
    p_draft = Post(user_id=ann.id, slot=now - timedelta(minutes=2), status="draft", text="Locked draft")
    db.add_all([p_approved, p_draft])
    await db.commit()

    # Hold FOR UPDATE row locks simulating an active user edit in api/v1/posts.py
    async with SessionLocal() as lock_session:
        await lock_session.execute(select(Post).where(Post.id.in_([p_approved.id, p_draft.id])).with_for_update())
        assert await scheduler.tick(now=now) == scheduler.TickResult()
        await db.refresh(p_approved)
        await db.refresh(p_draft)
        assert p_approved.status == "approved" and p_draft.status == "draft"
        assert fake_linkedin == []

    # Once unlocked, next tick processes both
    assert await scheduler.tick(now=now) == scheduler.TickResult(published=1, missed=1)


async def test_advisory_lock_prevents_overlapping_ticks(db, make_ready_user, fake_ai):
    now = datetime(2026, 12, 1, 1, 0, tzinfo=UTC)
    await make_ready_user("Ann", timezone="Asia/Kolkata")

    async with engine.connect() as conn:
        autocommit = await conn.execution_options(isolation_level="AUTOCOMMIT")
        assert (await autocommit.execute(text("SELECT pg_try_advisory_lock(:id)"), {"id": scheduler.SCHEDULER_LOCK_ID})).scalar()
        try:
            res = await scheduler.tick(now=now)
            assert res == scheduler.TickResult(skipped_lock=True)
            assert fake_ai == []
        finally:
            await autocommit.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": scheduler.SCHEDULER_LOCK_ID})


async def test_lifespan_starts_and_stops_scheduler(monkeypatch):
    started = asyncio.Event()
    cancelled = asyncio.Event()

    async def fake_run_forever(interval_seconds: int = 60):
        assert interval_seconds == 15
        started.set()
        try:
            await asyncio.sleep(3600)
        except asyncio.CancelledError:
            cancelled.set()
            raise

    monkeypatch.setattr(scheduler, "run_forever", fake_run_forever)
    monkeypatch.setattr(get_settings(), "scheduler_enabled", True)
    monkeypatch.setattr(get_settings(), "scheduler_interval_seconds", 15)

    async with lifespan(app):
        await asyncio.wait_for(started.wait(), timeout=2)
    assert cancelled.is_set()


async def test_draft_with_queued_idea_even_when_topics_empty(db, make_ready_user, fake_ai):
    now = datetime(2026, 12, 1, 1, 0, tzinfo=UTC)
    user = await make_ready_user("Ann", timezone="Asia/Kolkata", profile_overrides={"topics": []})
    db.add(Idea(user_id=user.id, text="Standalone queued idea"))
    await db.commit()

    res = await scheduler.tick(now=now)
    assert res == scheduler.TickResult(drafted=1)
    drafted_post = (await db.execute(select(Post).where(Post.user_id == user.id))).scalar_one()
    assert drafted_post.idea == "Standalone queued idea"


async def test_run_forever_survives_tick_error_and_exits_on_cancel(monkeypatch):
    calls = 0
    second_call = asyncio.Event()

    async def flaky_tick():
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("transient db error")
        second_call.set()
        return scheduler.TickResult()

    monkeypatch.setattr(scheduler, "tick", flaky_tick)
    task = asyncio.create_task(scheduler.run_forever(interval_seconds=0))
    await asyncio.wait_for(second_call.wait(), timeout=2)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert calls >= 2


async def test_scheduler_auto_replenishes_ideas_when_queue_empty(db, make_ready_user, monkeypatch):
    now = datetime(2026, 12, 1, 1, 0, tzinfo=UTC)  # Tue 06:30 IST
    user = await make_ready_user(
        "Ann",
        timezone="Asia/Kolkata",
        profile_overrides={"days": ["Tue"], "times": ["10:30"], "auto_suggest_ideas": True},
    )
    suggest_calls = []

    async def fake_generate(u, model, system, prompt):
        if "Suggest 5 ideas" in prompt:
            suggest_calls.append(u.id)
            return "1. Idea alpha\n2. Idea beta\n3. Idea gamma"
        return f"Draft from {prompt}"

    monkeypatch.setattr(ai, "generate", fake_generate)

    res = await scheduler.tick(now=now)
    assert res == scheduler.TickResult(drafted=1)
    assert suggest_calls == [user.id]

    post = (await db.execute(select(Post).where(Post.user_id == user.id))).scalar_one()
    assert post.idea == "Idea alpha"
    remaining = list((await db.execute(select(Idea.text).where(Idea.user_id == user.id).order_by(Idea.id))).scalars())
    assert remaining == ["Idea beta", "Idea gamma"]

    # Subsequent tick does not replenish again while ideas remain queued
    assert await scheduler.tick(now=now) == scheduler.TickResult()
    assert suggest_calls == [user.id]
