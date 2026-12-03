"""The per-user API with Gemini and LinkedIn faked."""
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import encrypt
from app.models import Feedback, Idea, LinkedInConnection, Post, Profile, User
from app.services import ai, linkedin
from app.services import posts as svc
from app.tests.conftest import ORIGIN, signed_in

PROFILE = {"about": "Backend engineer", "voice": "plain", "topics": ["APIs", "Teams"], "days": ["Tue", "Fri"], "times": ["10:30"]}


@pytest.fixture
def fake_ai(monkeypatch):
    calls = []

    async def generate(user, model, system, prompt):
        calls.append({"user": user.id, "system": system, "prompt": prompt})
        if "Suggest 5 ideas" in prompt:
            return "1. Idea one\n2. Idea two"
        return "X post" if "single X post" in prompt else f"Draft #{len(calls)} about APIs"

    async def image(user, model, prompt):
        return b"\x89PNG fake", ".png"
    monkeypatch.setattr(ai, "generate", generate)
    monkeypatch.setattr(ai, "image", image)
    return calls


@pytest.fixture
def published(monkeypatch):
    sent = []

    async def publish(conn, text, image=None):
        if not conn:
            raise linkedin.LinkedInError("Connect LinkedIn in Settings first")
        sent.append((conn.user_id, text, image))
        return "urn:li:share:1"
    monkeypatch.setattr(linkedin, "publish", publish)
    return sent


@pytest.fixture
async def ready_user(db, tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "data_dir", str(tmp_path))

    async def make(name="Ann", gemini=True, connected=True) -> User:
        u = User(name=name, timezone="Asia/Kolkata", gemini_key_enc=encrypt("AIza-key-" + name) if gemini else None,
                 profile=Profile(**PROFILE))
        db.add(u)
        await db.flush()
        if connected:
            db.add(LinkedInConnection(user_id=u.id, sub=f"sub-{name}", name=name, access_token_enc=encrypt("t"),
                                      expires_at=datetime.now(UTC) + timedelta(days=50)))
        await db.commit()
        return u
    return make


async def draft(client, idea="Why idempotency keys matter"):
    r = await client.post("/api/v1/ideas/draft", json={"idea": idea}, headers=ORIGIN)
    assert r.status_code == 200, r.text
    return r.json()


async def act(client, pid, action, **body):
    return await client.post(f"/api/v1/posts/{pid}/{action}", json=body or None, headers=ORIGIN)


async def test_profile_validation(client, ready_user):
    signed_in(client, await ready_user())
    good = (await client.get("/api/v1/profile")).json()
    assert good["topics"] == ["APIs", "Teams"]
    assert (await client.put("/api/v1/profile", json={**good, "topics": []}, headers=ORIGIN)).status_code == 422
    assert (await client.put("/api/v1/profile", json={**good, "times": ["9am"]}, headers=ORIGIN)).status_code == 422
    assert (await client.put("/api/v1/profile", json={**good, "days": ["Tue"], "times": []}, headers=ORIGIN)).status_code == 422
    unscheduled = (await client.put("/api/v1/profile", json={**good, "days": [], "times": []}, headers=ORIGIN))
    assert unscheduled.status_code == 200 and unscheduled.json()["days"] == []  # profile first, schedule later
    r = await client.put("/api/v1/profile", json={**good, "days": ["Fri", "Mon"], "times": ["18:00", "09:00"]}, headers=ORIGIN)
    assert r.json()["days"] == ["Mon", "Fri"] and r.json()["times"] == ["09:00", "18:00"]


async def test_draft_lands_in_next_free_slot(client, ready_user, fake_ai):
    signed_in(client, await ready_user())
    a, b = await draft(client), await draft(client, "Second idea")
    assert a["status"] == "draft" and a["slot"] < b["slot"] and a["text"].startswith("Draft")
    assert "Why idempotency keys matter" in fake_ai[0]["prompt"] and "Backend engineer" in fake_ai[0]["system"]
    assert datetime.fromisoformat(a["slot"]).astimezone(UTC).strftime("%H:%M") == "05:00"  # 10:30 IST


async def test_actions_follow_the_rules(client, ready_user, fake_ai, published, db):
    signed_in(client, await ready_user())
    pid = (await draft(client))["id"]
    r = await act(client, pid, "approve", text="It saved [X ms] per call")
    assert r.status_code == 400 and "placeholder [X ms]" in r.json()["detail"]
    r = await act(client, pid, "save", text="x" * 3001)
    assert r.status_code == 400 and r.json()["detail"] == "Post must be 1 to 3000 characters"  # our message, not a schema error
    assert (await act(client, pid, "save", text="Edited text")).json()["post"]["text"] == "Edited text"
    assert (await act(client, pid, "approve")).json()["post"]["status"] == "approved"
    r = await act(client, pid, "regenerate", feedback="shorter please")
    assert r.json()["message"] == "Regenerated (feedback remembered)" and r.json()["post"]["status"] == "draft"
    assert "shorter please" in fake_ai[-1]["prompt"] and "Edited text" in fake_ai[-1]["prompt"]
    assert (await client.get("/api/v1/feedback")).json()[0]["text"] == "shorter please"
    assert (await act(client, pid, "x")).json()["post"]["x_text"] == "X post"
    first = (await act(client, pid, "image")).json()["post"]
    assert first["has_image"] and first["image_url"].startswith(f"/api/v1/posts/{pid}/image?v=post-{pid}-")
    img = await client.get(f"/api/v1/posts/{pid}/image")
    assert img.status_code == 200 and img.content == b"\x89PNG fake"
    r = await act(client, pid, "post_now")
    assert r.json()["message"] == "Published to LinkedIn" and r.json()["post"]["status"] == "published"
    assert published[0][1].startswith("Draft") and published[0][2].name.startswith(f"post-{pid}-")
    assert (await act(client, pid, "approve")).json()["detail"] == "Already published"
    assert (await act(client, pid, "save_x", x_text="still editable")).status_code == 200
    assert (await act(client, pid, "delete")).status_code == 422  # not an action


async def test_skip_and_post_now_without_linkedin(client, ready_user, fake_ai, published):
    signed_in(client, await ready_user(connected=False))
    pid = (await draft(client))["id"]
    r = await act(client, pid, "post_now")
    assert r.json()["post"]["status"] == "failed" and "Connect LinkedIn" in r.json()["post"]["error"]
    assert (await act(client, pid, "skip")).json()["post"]["status"] == "skipped"


async def test_needs_own_gemini_key(client, ready_user):
    signed_in(client, await ready_user(gemini=False))
    r = await client.post("/api/v1/ideas/draft", json={"idea": "x"}, headers=ORIGIN)
    assert r.status_code == 409 and "Gemini API key" in r.json()["detail"]


async def test_ideas_queue_suggest_and_queued_idea_used_first(client, ready_user, fake_ai, db):
    u = await ready_user()
    signed_in(client, u)
    assert (await client.post("/api/v1/ideas", json={"text": "first\n\nsecond"}, headers=ORIGIN)).json() == {"queued": 2}
    assert [i["text"] for i in (await client.get("/api/v1/ideas")).json()] == ["first", "second"]
    assert (await client.post("/api/v1/ideas/suggest", headers=ORIGIN)).json() == {"ideas": ["Idea one", "Idea two"]}
    slot = await svc.next_free_slot(db, u)
    post = await svc.insert_draft(db, u, slot)
    assert post.idea == "first" and [i["text"] for i in (await client.get("/api/v1/ideas")).json()] == ["second"]


async def test_calendar_in_user_timezone(client, ready_user, fake_ai):
    signed_in(client, await ready_user())
    pid = (await draft(client))["id"]
    cal = (await client.get("/api/v1/calendar")).json()
    entries = [e for d in cal["days"] for e in d["entries"]]
    assert cal["timezone"] == "Asia/Kolkata" and any(e["post_id"] == pid and e["time"] == "10:30" for e in entries)
    assert any(e["status"] == "open" for e in entries)
    assert next(e for e in entries if e["post_id"] == pid)["post"]["text"].startswith("Draft")


async def test_calendar_week_offset(client, ready_user, db):
    u = await ready_user()
    signed_in(client, u)
    db.add_all([Post(user_id=u.id, slot=datetime.now(UTC) + timedelta(weeks=w), status="draft", text=f"week {w}") for w in (-3, 0, 10)])
    await db.commit()

    async def week(offset):
        cal = (await client.get("/api/v1/calendar", params={"weeks": 1, "offset": offset})).json()
        entries = [e for d in cal["days"] for e in d["entries"]]
        return cal, [e["post"]["text"] for e in entries if e["post"]], [e for e in entries if e["status"] == "open"]
    this, texts, _ = await week(0)
    assert len(this["days"]) == 7 and this["today"] in [d["date"] for d in this["days"]] and texts == ["week 0"]
    _, texts, opened = await week(-3)
    assert texts == ["week -3"] and not opened  # no open slots in the past
    _, texts, opened = await week(10)
    assert texts == ["week 10"] and len(opened) == 2  # Tue and Fri, beyond the default horizon
    assert (await client.get("/api/v1/calendar?offset=53")).status_code == 422


async def test_users_never_see_or_touch_each_others_data(client, ready_user, fake_ai, published, db):
    """User B tries every route against user A's post, idea, feedback and image."""
    a, b = await ready_user("Ann"), await ready_user("Bob")
    signed_in(client, a)
    pid = (await draft(client))["id"]
    await act(client, pid, "image")
    await act(client, pid, "regenerate", feedback="A's private preference")
    await client.post("/api/v1/ideas", json={"text": "A's secret idea"}, headers=ORIGIN)
    idea_id = (await client.get("/api/v1/ideas")).json()[0]["id"]
    fb_id = (await client.get("/api/v1/feedback")).json()[0]["id"]
    before = (await client.get(f"/api/v1/posts/{pid}")).json()

    client.cookies.clear()
    signed_in(client, b)
    assert (await client.get(f"/api/v1/posts/{pid}")).status_code == 404
    assert (await client.get(f"/api/v1/posts/{pid}/image")).status_code == 404
    for action in ("approve", "save", "skip", "regenerate", "post_now", "x", "save_x", "image", "image_remove"):
        assert (await act(client, pid, action, text="hijack", x_text="hijack")).status_code == 404, action
    assert (await client.delete(f"/api/v1/ideas/{idea_id}", headers=ORIGIN)).status_code == 404
    assert (await client.delete(f"/api/v1/feedback/{fb_id}", headers=ORIGIN)).status_code == 404
    assert (await client.get("/api/v1/posts")).json() == [] and (await client.get("/api/v1/posts?view=history")).json() == []
    assert (await client.get("/api/v1/ideas")).json() == [] and (await client.get("/api/v1/feedback")).json() == []
    cal = (await client.get("/api/v1/calendar")).json()
    assert not any(e["post_id"] == pid for d in cal["days"] for e in d["entries"])
    # B's own draft never learns from A's posts or feedback
    await draft(client, "Bob's idea")
    seen_by_b = fake_ai[-1]["system"] + fake_ai[-1]["prompt"]
    assert fake_ai[-1]["user"] == b.id and not published
    assert "A's private preference" not in seen_by_b and before["text"] not in seen_by_b and "A's secret idea" not in seen_by_b

    client.cookies.clear()
    signed_in(client, a)
    assert (await client.get(f"/api/v1/posts/{pid}")).json() == before
    assert (await db.execute(select(Idea).where(Idea.id == idea_id))).scalar_one().user_id == a.id
    assert (await db.execute(select(Feedback).where(Feedback.id == fb_id))).scalar_one().user_id == a.id
    assert (await db.execute(select(Post).where(Post.user_id == b.id))).scalars().all()  # B's own draft exists


async def test_writes_need_origin(client, ready_user, fake_ai):
    signed_in(client, await ready_user())
    pid = (await draft(client))["id"]
    assert (await client.post(f"/api/v1/posts/{pid}/skip")).status_code == 403
    assert (await client.post("/api/v1/ideas", json={"text": "x"})).status_code == 403


async def test_next_draft_status_and_auto_suggest_toggle(client, ready_user):
    # User missing Gemini and LinkedIn gets blockers + warnings
    blocked_user = await ready_user("Blocked", gemini=False, connected=False)
    signed_in(client, blocked_user)
    nxt = (await client.get("/api/v1/ideas/next")).json()
    assert not nxt["ready"]
    assert "Missing Gemini API key" in nxt["blockers"]
    assert "LinkedIn not connected" in nxt["warnings"]
    assert nxt["source"] == "auto_suggest" and nxt["preview"] == "APIs"

    # Ready user: shows auto_suggest -> queued idea -> topic when auto_suggest toggled off
    client.cookies.clear()
    ready = await ready_user("Ready", gemini=True, connected=True)
    signed_in(client, ready)
    r1 = (await client.get("/api/v1/ideas/next")).json()
    assert r1["ready"] and r1["blockers"] == [] and r1["warnings"] == []
    assert r1["source"] == "auto_suggest" and r1["next_slot"] is not None and r1["draft_at"] is not None

    await client.post("/api/v1/ideas", json={"text": "Queued first"}, headers=ORIGIN)
    r2 = (await client.get("/api/v1/ideas/next")).json()
    assert r2["source"] == "idea" and r2["preview"] == "Queued first" and r2["queued_ideas"] == 1

    # Disable auto_suggest_ideas and clear queue -> topic source
    prof = (await client.get("/api/v1/profile")).json()
    put_res = await client.put("/api/v1/profile", json={**prof, "auto_suggest_ideas": False}, headers=ORIGIN)
    assert put_res.status_code == 200 and put_res.json()["auto_suggest_ideas"] is False
    idea_id = (await client.get("/api/v1/ideas")).json()[0]["id"]
    await client.delete(f"/api/v1/ideas/{idea_id}", headers=ORIGIN)
    r3 = (await client.get("/api/v1/ideas/next")).json()
    assert r3["source"] == "topic" and r3["preview"] == "APIs" and r3["auto_suggest_ideas"] is False


async def test_custom_draft_slot_and_reschedule_override(client, ready_user, fake_ai, published, db):
    u = await ready_user()
    signed_in(client, u)

    # Custom date/time in user's local timezone (Asia/Kolkata -> UTC - 5h30m)
    future_date = (datetime.now(UTC) + timedelta(days=3)).date()
    custom_local = f"{future_date.isoformat()}T14:15"
    r_custom = await client.post("/api/v1/ideas/draft", json={"idea": "Custom slot idea", "local_slot": custom_local}, headers=ORIGIN)
    assert r_custom.status_code == 200
    custom_post = r_custom.json()
    assert datetime.fromisoformat(custom_post["slot"]).astimezone(UTC).strftime("%H:%M") == "08:45"  # 14:15 IST

    # Duplicate custom slot is refused
    dup = await client.post("/api/v1/ideas/draft", json={"idea": "Dup", "local_slot": custom_local}, headers=ORIGIN)
    assert dup.status_code == 409

    # Past slot is refused
    assert (await client.post("/api/v1/ideas/draft", json={"idea": "Past", "local_slot": "2020-01-01T10:00"}, headers=ORIGIN)).status_code == 400

    # Default draft still uses next_free_slot (Tue/Fri 10:30 IST = 05:00 UTC)
    default_post = await draft(client, "Default slot idea")
    assert datetime.fromisoformat(default_post["slot"]).astimezone(UTC).strftime("%H:%M") == "05:00"

    # Reschedule default_post onto a different custom day/time; collision with custom_post fails
    assert (await act(client, default_post["id"], "reschedule", local_slot=custom_local)).status_code == 400
    new_date = (datetime.now(UTC) + timedelta(days=5)).date()
    new_local = f"{new_date.isoformat()}T19:45"
    res = await act(client, default_post["id"], "reschedule", local_slot=new_local)
    assert res.status_code == 200 and "19:45" in res.json()["message"]

    # Calendar reflects the custom date/time override
    cal = (await client.get("/api/v1/calendar")).json()
    day_entry = next(d for d in cal["days"] if d["date"] == new_date.isoformat())
    assert any(e["post_id"] == default_post["id"] and e["time"] == "19:45" for e in day_entry["entries"])

    # Missed post can be rescued by rescheduling -> becomes draft again
    missed = Post(user_id=u.id, slot=datetime.now(UTC) - timedelta(hours=2), status="missed", text="Missed post")
    db.add(missed)
    await db.commit()
    rescue_local = f"{(datetime.now(UTC) + timedelta(days=6)).date().isoformat()}T11:00"
    rescued = await act(client, missed.id, "reschedule", local_slot=rescue_local)
    assert rescued.status_code == 200 and rescued.json()["post"]["status"] == "draft"

    # Published post cannot be rescheduled
    await act(client, default_post["id"], "post_now")
    assert (await act(client, default_post["id"], "reschedule", local_slot=rescue_local)).status_code == 400
