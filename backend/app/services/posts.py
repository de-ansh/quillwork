"""What can happen to a user's posts. Same rules as the single-user app: placeholders block approving, published is final."""
import re
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import Feedback, Idea, LinkedInConnection, Post, Profile, User
from app.services import ai, linkedin
from app.services.links import link_source
from app.services.schedule import check_schedule, format_slot, upcoming_slots
from app.services.writing import (
    IMAGE_PROMPT,
    PLACEHOLDER,
    URL,
    build_prompt,
    parse_ideas,
    pick_topic,
    suggest_prompt,
    voice_examples,
    x_prompt,
)

EDITABLE = ("draft", "approved", "failed")


class ActionError(ValueError):
    """A refusal the user should see, like 'Fill in the placeholder [X ms] first'."""


def profile_dict(p: Profile) -> dict:
    return {k: getattr(p, k) for k in ("about", "voice", "audience", "formatting", "hashtags", "avoid", "topics")}


def image_path(post: Post) -> Path | None:
    return Path(get_settings().data_dir) / "images" / str(post.user_id) / post.image if post.image else None


async def write_post(db: AsyncSession, user: User, profile: Profile, idea=None, feedback=None, current=None, topic=None) -> str:
    uid = user.id
    recent = [t[:300] for t in (await db.execute(select(Post.text).where(Post.user_id == uid, Post.text.is_not(None))
                                                 .order_by(Post.id.desc()).limit(8))).scalars()]
    rows = (await db.execute(select(Post.text, Post.ai_text).where(Post.user_id == uid, Post.status.in_(("published", "approved")),
                                                                   Post.text.is_not(None)).order_by(Post.id.desc()).limit(20))).all()
    prefs = list((await db.execute(select(Feedback.text).where(Feedback.user_id == uid).order_by(Feedback.id.desc()).limit(5))).scalars())
    system, prompt = build_prompt(profile_dict(profile), idea, recent, voice_examples([tuple(r) for r in rows]), prefs, feedback,
                                  current, topic, await link_source(idea))
    return await ai.generate(user, profile.model, system, prompt)


async def insert_draft(db: AsyncSession, user: User, slot: datetime, idea: str | None = None) -> Post:
    """Write a draft for one slot: the given idea, else the oldest queued idea, else the least recently used topic."""
    profile = await db.get(Profile, user.id)
    queued = None if idea else (await db.execute(select(Idea).where(Idea.user_id == user.id).order_by(Idea.id).limit(1))).scalar_one_or_none()
    idea = idea or (queued.text if queued else None)
    topic = None
    if not idea:
        last = dict((await db.execute(select(Post.topic, func.max(Post.slot)).where(Post.user_id == user.id, Post.topic.is_not(None))
                                      .group_by(Post.topic))).all())
        topic = pick_topic(profile.topics, {k: v.isoformat() for k, v in last.items() if v})
    text = await write_post(db, user, profile, idea=idea, topic=topic)
    post = Post(user_id=user.id, slot=slot, idea=idea, topic=topic, text=text, ai_text=text, status="draft")
    db.add(post)
    if queued:  # used up only once its draft exists
        await db.delete(queued)
    await db.commit()
    return post


async def next_free_slot(db: AsyncSession, user: User) -> datetime | None:
    profile = await db.get(Profile, user.id)
    taken = set((await db.execute(select(Post.slot).where(Post.user_id == user.id, Post.slot.is_not(None)))).scalars())
    return next((s for s in upcoming_slots(profile.days, profile.times, user.timezone, horizon_days=30) if s not in taken), None)


def split_links(text: str) -> tuple[str, str | None]:
    """(text without its links, the links) for posting links as the first comment. A post that is only a link keeps it."""
    found = URL.findall(text)  # matches can carry trailing punctuation: remove all of it from the post, not from the link
    links = list(dict.fromkeys(m.rstrip(".,;:!?)]'\"") for m in found))
    if not links:
        return text, None
    body = text
    for match in sorted(set(found), key=len, reverse=True):
        body = body.replace(match, "")
    body = re.sub(r"[ \t]{2,}", " ", body)
    body = re.sub(r"[ \t]+\n", "\n", body)
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    return (body, "\n".join(links)) if body else (text, None)


async def publish(db: AsyncSession, user: User, post: Post) -> str:
    conn = await db.get(LinkedInConnection, user.id)
    profile = await db.get(Profile, user.id)
    body, links = split_links(post.text or "") if profile and profile.link_in_comment else (post.text, None)
    try:
        post.linkedin_id = await linkedin.publish(conn, body, image_path(post))
        post.status, post.published_at, post.error = "published", datetime.now(UTC), None
        msg = "Published to LinkedIn"
    except linkedin.LinkedInError as e:
        post.status, post.error = "failed", str(e)[:500]
        msg = f"Publish failed: {e}"
    if links and post.status == "published":
        try:
            await linkedin.comment(conn, post.linkedin_id, links)
            msg += ", link in the first comment"
        except linkedin.LinkedInError as e:  # the post is already live, so it stays published
            post.error = f"Published, but the link comment failed: {e}"[:500]
            msg += f". The link comment failed: {e}"
    await db.commit()
    return msg


def _drop_image(post: Post) -> None:
    if (p := image_path(post)) is not None:
        p.unlink(missing_ok=True)


def parse_target_slot(
    user: User, slot: datetime | None = None, local_slot: str | None = None, now: datetime | None = None
) -> datetime:
    """Resolve a user-chosen UTC datetime or local 'YYYY-MM-DDTHH:MM' string into a future UTC minute instant."""
    if local_slot:
        try:
            naive = datetime.strptime(local_slot.strip(), "%Y-%m-%dT%H:%M")
        except ValueError:
            raise ActionError("Pick a valid date and time") from None
        try:
            zone = ZoneInfo(user.timezone)
        except (ZoneInfoNotFoundError, ValueError):
            raise ActionError("Invalid time zone") from None
        target = naive.replace(tzinfo=zone).astimezone(UTC)
    elif slot is not None:
        target = (slot.replace(tzinfo=UTC) if slot.tzinfo is None else slot.astimezone(UTC)).replace(second=0, microsecond=0)
    else:
        raise ActionError("Pick a date and time")
    if target <= (now or datetime.now(UTC)):
        raise ActionError("Pick a future date and time")
    return target


async def act(
    db: AsyncSession,
    user: User,
    post: Post,
    do: str,
    text: str | None = None,
    feedback: str | None = None,
    x_text: str | None = None,
    slot: datetime | None = None,
    local_slot: str | None = None,
) -> str:
    """One action on a post the caller already loaded for this user (with a row lock). Returns a message, raises ActionError."""
    if post.status == "published" and do not in ("x", "save_x"):
        raise ActionError("Already published")
    text = (text or "").strip() or None
    if x_text is not None:
        post.x_text = x_text.strip() or None
    if do in ("approve", "save", "post_now"):
        body = text if text is not None else (post.text or "")
        if not 0 < len(body) <= 3000:
            raise ActionError("Post must be 1 to 3000 characters")
        if do != "save" and (m := PLACEHOLDER.search(body)):
            raise ActionError(f"Fill in the placeholder {m[0]} before approving or posting")
        if do != "save" and post.status not in EDITABLE:
            raise ActionError(f"A {post.status} post can't be approved or posted")
        post.text = body
    profile = await db.get(Profile, user.id)
    if do == "approve":
        if post.slot is None or post.slot <= datetime.now(UTC):
            raise ActionError("That slot has passed: use Post now instead")
        post.status, msg = "approved", "Approved"
    elif do == "save":
        msg = "Saved"
    elif do == "save_x":
        msg = "X text saved"
    elif do == "skip":
        post.status, msg = "skipped", "Skipped"
    elif do == "regenerate":
        fb = (feedback or "").strip() or None
        new = await write_post(db, user, profile, idea=post.idea, feedback=fb, current=text or post.text, topic=post.topic)
        post.text, post.ai_text, post.status, post.error = new, new, "draft", None
        if fb and not (await db.execute(select(Feedback).where(Feedback.user_id == user.id, Feedback.text == fb))).first():
            db.add(Feedback(user_id=user.id, text=fb[:500]))
        msg = "Regenerated" + (" (feedback remembered)" if fb else "")
    elif do == "x":
        system, prompt = x_prompt(profile_dict(profile), text or post.text or "")
        out = await ai.generate(user, profile.model, system, prompt)
        if len(out) > 280:
            out = await ai.generate(user, profile.model, system, f"Shorten this to under 270 characters, same meaning and voice:\n\n{out}")
        post.x_text, msg = out[:280], "X version written"
    elif do == "image":
        data, ext = await ai.image(user, profile.image_model, IMAGE_PROMPT + (text or post.text or "")[:1500])
        folder = Path(get_settings().data_dir) / "images" / str(user.id)
        folder.mkdir(parents=True, exist_ok=True)
        name = f"post-{post.id}-{int(time.time())}{ext}"  # new name each time so browsers show the new image
        (folder / name).write_bytes(data)
        _drop_image(post)
        post.image, msg = name, "Image created"
    elif do == "image_remove":
        _drop_image(post)
        post.image, msg = None, "Image removed"
    elif do == "reschedule":
        target = parse_target_slot(user, slot=slot, local_slot=local_slot)
        conflict = (
            await db.execute(select(Post.id).where(Post.user_id == user.id, Post.slot == target, Post.id != post.id).limit(1))
        ).first()
        if conflict:
            raise ActionError("Another post is already scheduled for that date and time")
        post.slot = target
        if post.status in ("failed", "missed", "skipped"):
            post.status = "draft"
            post.error = None
        msg = f"Scheduled for {format_slot(target, user.timezone)}"
    elif do == "post_now":
        return await publish(db, user, post)
    else:
        raise ActionError("Unknown action")
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise ActionError("Another post is already scheduled for that date and time") from None
    return msg


async def queue_ideas(db: AsyncSession, user: User, text: str) -> int:
    ideas = [x.strip()[:1000] for x in text.splitlines() if x.strip()]
    db.add_all(Idea(user_id=user.id, text=x) for x in ideas)
    await db.commit()
    return len(ideas)


async def forget(db: AsyncSession, model, user: User, item_id: int) -> bool:
    r = await db.execute(delete(model).where(model.id == item_id, model.user_id == user.id))
    await db.commit()
    return r.rowcount > 0


async def suggest_ideas(db: AsyncSession, user: User, profile: Profile | None = None) -> list[str]:
    profile = profile or await db.get(Profile, user.id)
    recent = [
        t[:200]
        for t in (
            await db.execute(
                select(Post.text).where(Post.user_id == user.id, Post.text.is_not(None)).order_by(Post.id.desc()).limit(10)
            )
        ).scalars()
    ]
    queued = list((await db.execute(select(Idea.text).where(Idea.user_id == user.id))).scalars())
    system, prompt = suggest_prompt(profile_dict(profile), recent, queued)
    return parse_ideas(await ai.generate(user, profile.model, system, prompt))


async def replenish_ideas(db: AsyncSession, user: User, profile: Profile | None = None) -> int:
    """Auto-generate up to 5 ideas into the queue when it is empty and auto_suggest_ideas is enabled."""
    profile = profile or await db.get(Profile, user.id)
    if not profile or not profile.auto_suggest_ideas or not profile.topics or not user.gemini_key_enc:
        return 0
    if (await db.execute(select(Idea.id).where(Idea.user_id == user.id).limit(1))).first():
        return 0
    ideas = await suggest_ideas(db, user, profile)
    if not ideas:
        return 0
    db.add_all(Idea(user_id=user.id, text=x[:1000]) for x in ideas)
    await db.commit()
    return len(ideas)


async def next_draft_status(db: AsyncSession, user: User, now: datetime | None = None) -> dict:
    """Inspect scheduler readiness, next open slot, and what idea or topic will be used next."""
    now = now or datetime.now(UTC)
    profile = await db.get(Profile, user.id)
    li = await db.get(LinkedInConnection, user.id)

    blockers: list[str] = []
    warnings: list[str] = []
    if not user.gemini_key_enc:
        blockers.append("Missing Gemini API key")

    tz_ok = True
    try:
        ZoneInfo(user.timezone)
    except (ZoneInfoNotFoundError, ValueError):
        tz_ok = False
        blockers.append(f"Invalid timezone: {user.timezone}")

    queued_rows = list((await db.execute(select(Idea.text).where(Idea.user_id == user.id).order_by(Idea.id))).scalars())

    sched_ok = False
    if not profile:
        blockers.append("Profile not configured")
    else:
        if not profile.days or not profile.times:
            blockers.append("No posting days or times configured")
        elif err := check_schedule(profile.days, profile.times, profile.draft_hours_ahead):
            blockers.append(err)
        else:
            sched_ok = True
        if not profile.topics and not queued_rows:
            blockers.append("Add at least one topic or queued idea")

    if not li:
        warnings.append("LinkedIn not connected")
    elif li.expires_at <= now:
        warnings.append("LinkedIn connection expired")

    next_slot: datetime | None = None
    draft_at: datetime | None = None
    if profile and sched_ok and tz_ok:
        taken = set((await db.execute(select(Post.slot).where(Post.user_id == user.id, Post.slot.is_not(None)))).scalars())
        next_slot = next(
            (s for s in upcoming_slots(profile.days, profile.times, user.timezone, now=now, horizon_days=30) if s not in taken),
            None,
        )
        if next_slot is not None:
            draft_at = next_slot - timedelta(hours=profile.draft_hours_ahead)
        else:
            warnings.append("No open slot in the next 30 days")

    if queued_rows:
        source, preview = "idea", queued_rows[0]
    elif profile and profile.topics:
        last = dict(
            (
                await db.execute(
                    select(Post.topic, func.max(Post.slot))
                    .where(Post.user_id == user.id, Post.topic.is_not(None))
                    .group_by(Post.topic)
                )
            ).all()
        )
        preview = pick_topic(profile.topics, {k: v.isoformat() for k, v in last.items() if v})
        source = "auto_suggest" if profile.auto_suggest_ideas else "topic"
    else:
        source, preview = "none", None

    return {
        "ready": not blockers,
        "blockers": blockers,
        "warnings": warnings,
        "next_slot": next_slot,
        "draft_at": draft_at,
        "source": source,
        "preview": preview,
        "queued_ideas": len(queued_rows),
        "auto_suggest_ideas": bool(profile.auto_suggest_ideas) if profile else True,
        "draft_hours_ahead": profile.draft_hours_ahead if profile else 24,
    }
