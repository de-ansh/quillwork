"""Multi-user background scheduler: drafts upcoming slots, publishes approved posts, marks missed drafts."""
import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.core.database import SessionLocal, engine
from app.models import Idea, LinkedInConnection, Post, Profile, User
from app.services import ai, email, posts, slack
from app.services.schedule import check_schedule, format_slot, upcoming_slots

logger = logging.getLogger(__name__)

GRACE = timedelta(hours=6)  # how late an approved post may still go out automatically
SCHEDULER_LOCK_ID = 748_291_042  # Postgres advisory lock id so concurrent workers never double-run a tick


@dataclass(frozen=True)
class TickResult:
    drafted: int = 0
    published: int = 0
    failed: int = 0
    missed: int = 0
    reminded: int = 0
    warned: int = 0
    skipped_lock: bool = False


@asynccontextmanager
async def _advisory_lock(lock_engine: AsyncEngine):
    async with lock_engine.connect() as conn:
        autocommit_conn = await conn.execution_options(isolation_level="AUTOCOMMIT")
        acquired = bool(
            (await autocommit_conn.execute(text("SELECT pg_try_advisory_lock(:id)"), {"id": SCHEDULER_LOCK_ID})).scalar()
        )
        if not acquired:
            yield False
            return
        try:
            yield True
        finally:
            with suppress(Exception):
                await autocommit_conn.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": SCHEDULER_LOCK_ID})


async def _draft_for_user(session_factory: async_sessionmaker[AsyncSession], user_id: int, now: datetime) -> int:
    async with session_factory() as db:
        try:
            user = await db.get(User, user_id)
            profile = await db.get(Profile, user_id)
            if not user or not profile or not user.gemini_key_enc or not profile.days or not profile.times:
                return 0
            if err := check_schedule(profile.days, profile.times, profile.draft_hours_ahead):
                logger.warning("Skipping invalid schedule for user_id=%s: %s", user_id, err)
                return 0
            if not profile.topics:
                has_idea = (await db.execute(select(Idea.id).where(Idea.user_id == user_id).limit(1))).first()
                if not has_idea:
                    return 0
            try:
                ZoneInfo(user.timezone)
            except (ZoneInfoNotFoundError, ValueError):
                logger.warning("Skipping invalid timezone for user_id=%s: %r", user_id, user.timezone)
                return 0

            if profile.auto_suggest_ideas and profile.topics:
                try:
                    await posts.replenish_ideas(db, user, profile)
                except (ai.NoGeminiKey, ai.AIError) as e:
                    await db.rollback()
                    logger.warning("Auto-suggest ideas failed for user_id=%s: %s", user_id, e)
                    return 0

            ahead = timedelta(hours=profile.draft_hours_ahead)
            due_slots = [s for s in upcoming_slots(profile.days, profile.times, user.timezone, now=now) if s - now <= ahead]
            if not due_slots:
                return 0
            taken = set((await db.execute(select(Post.slot).where(Post.user_id == user_id, Post.slot.in_(due_slots)))).scalars())

            drafted = 0
            for slot in due_slots:
                if slot in taken:
                    continue
                try:
                    post = await posts.insert_draft(db, user, slot)
                    drafted += 1
                    await slack.send_draft(db, user, post)
                    await email.send(user, f"Draft ready for {format_slot(slot, user.timezone)}",
                                     f"Quillwork wrote your next LinkedIn post:\n\n{post.text}\n\nApprove it before the slot, or it won't be posted.",
                                     "/calendar")
                except IntegrityError:
                    await db.rollback()
                    user = await db.get(User, user_id)
                    if not user:
                        break
                except (ai.NoGeminiKey, ai.AIError) as e:
                    await db.rollback()
                    logger.warning("Draft failed for user_id=%s slot=%s: %s", user_id, slot.isoformat(), e)
                    break
            return drafted
        except Exception:
            await db.rollback()
            logger.exception("Unexpected error drafting for user_id=%s", user_id)
            return 0


async def _draft_upcoming(session_factory: async_sessionmaker[AsyncSession], now: datetime) -> int:
    async with session_factory() as db:
        user_ids = list(
            (
                await db.execute(
                    select(User.id)
                    .join(Profile, Profile.user_id == User.id)
                    .where(User.gemini_key_enc.is_not(None))
                    .order_by(User.id)
                )
            ).scalars()
        )
    drafted = 0
    for user_id in user_ids:
        drafted += await _draft_for_user(session_factory, user_id, now)
    return drafted


async def _publish_one(session_factory: async_sessionmaker[AsyncSession], post_id: int, now: datetime) -> str | None:
    async with session_factory() as db:
        try:
            post = (
                await db.execute(
                    select(Post)
                    .where(Post.id == post_id, Post.status == "approved", Post.slot.is_not(None), Post.slot <= now)
                    .with_for_update(skip_locked=True)
                )
            ).scalar_one_or_none()
            if post is None or post.slot is None:
                return None
            user = await db.get(User, post.user_id)
            if user is None:
                return None
            if post.slot >= now - GRACE:
                msg = await posts.publish(db, user, post)
                await slack.send_text(user, msg)
                if post.status == "failed":
                    await email.send(user, "A LinkedIn post failed to publish", f"{msg}\n\nOpen it to post it now or skip it.")
                return post.status
            post.status = "failed"
            post.error = f"Quillwork was not running at {format_slot(post.slot, user.timezone)}. Post now or Skip."
            await db.commit()
            await slack.send_text(user, post.error)
            await email.send(user, "A LinkedIn post wasn't published", post.error)
            return "failed"
        except Exception:
            await db.rollback()
            logger.exception("Unexpected error publishing post_id=%s", post_id)
            return None


async def _publish_due(session_factory: async_sessionmaker[AsyncSession], now: datetime) -> tuple[int, int]:
    async with session_factory() as db:
        post_ids = list(
            (
                await db.execute(
                    select(Post.id)
                    .where(Post.status == "approved", Post.slot.is_not(None), Post.slot <= now)
                    .order_by(Post.slot, Post.id)
                )
            ).scalars()
        )
    published = failed = 0
    for post_id in post_ids:
        outcome = await _publish_one(session_factory, post_id, now)
        if outcome == "published":
            published += 1
        elif outcome == "failed":
            failed += 1
    return published, failed


async def _mark_missed(session_factory: async_sessionmaker[AsyncSession], now: datetime) -> int:
    async with session_factory() as db:
        locked_ids = (
            select(Post.id)
            .where(Post.status == "draft", Post.slot.is_not(None), Post.slot < now)
            .with_for_update(skip_locked=True)
        )
        res = await db.execute(update(Post).where(Post.id.in_(locked_ids)).values(status="missed"))
        await db.commit()
        return int(res.rowcount or 0)


async def _remind_due(session_factory: async_sessionmaker[AsyncSession], now: datetime) -> int:
    async with session_factory() as db:
        rows = (
            await db.execute(
                select(Post.id)
                .join(User, User.id == Post.user_id)
                .where(
                    Post.status == "published",
                    Post.reminded.is_(False),
                    Post.published_at.is_not(None),
                    Post.published_at.between(now - timedelta(hours=3), now - timedelta(hours=1)),
                    User.slack_bot_token_enc.is_not(None),
                    User.slack_user_id.is_not(None),
                )
            )
        ).scalars().all()
    reminded = 0
    for post_id in rows:
        async with session_factory() as db:
            post = (
                await db.execute(
                    select(Post)
                    .where(Post.id == post_id, Post.status == "published", Post.reminded.is_(False))
                    .with_for_update(skip_locked=True)
                )
            ).scalar_one_or_none()
            if post is None:
                continue
            user = await db.get(User, post.user_id)
            if user and await slack.send_text(user, "Your post has been live for an hour: reply to comments now"):
                post.reminded = True
                await db.commit()
                reminded += 1
    return reminded


EXPIRY_WARNING = timedelta(days=7)


async def _warn_expiring(session_factory: async_sessionmaker[AsyncSession], now: datetime) -> int:
    """Once per LinkedIn connection, a week before it expires: reconnecting sets a new expiry, which re-arms the warning."""
    async with session_factory() as db:
        conns = (await db.execute(
            select(LinkedInConnection).where(LinkedInConnection.expires_at > now, LinkedInConnection.expires_at <= now + EXPIRY_WARNING)
            .with_for_update(skip_locked=True))).scalars().all()
        warned = 0
        for conn in conns:
            if conn.expiry_warned_for == conn.expires_at:
                continue
            user = await db.get(User, conn.user_id)
            days = max(1, (conn.expires_at - now).days)
            text_ = f"Your LinkedIn connection expires in {days} day{'s' if days > 1 else ''}. Reconnect LinkedIn in Settings, or scheduled posts will fail."
            await slack.send_text(user, text_)
            await email.send(user, "Reconnect LinkedIn to keep posting", text_, "/settings#linkedin")
            conn.expiry_warned_for = conn.expires_at
            warned += 1
        await db.commit()
        return warned


async def tick(
    now: datetime | None = None,
    session_factory: async_sessionmaker[AsyncSession] = SessionLocal,
    lock_engine: AsyncEngine | None = None,
) -> TickResult:
    """Run one scheduler pass across all users: draft upcoming slots, publish due posts, mark missed drafts."""
    now = now or datetime.now(UTC)
    lock_eng = lock_engine or session_factory.kw.get("bind") or engine
    async with _advisory_lock(lock_eng) as acquired:
        if not acquired:
            return TickResult(skipped_lock=True)
        drafted = await _draft_upcoming(session_factory, now)
        published, failed = await _publish_due(session_factory, now)
        missed = await _mark_missed(session_factory, now)
        reminded = await _remind_due(session_factory, now)
        warned = await _warn_expiring(session_factory, now)
    if drafted or published or failed or missed or reminded or warned:
        logger.info(
            "Scheduler tick: drafted=%s published=%s failed=%s missed=%s reminded=%s warned=%s",
            drafted,
            published,
            failed,
            missed,
            reminded,
            warned,
        )
    return TickResult(drafted=drafted, published=published, failed=failed, missed=missed, reminded=reminded, warned=warned)


async def run_forever(interval_seconds: int = 60) -> None:
    """Run scheduler ticks periodically until cancelled."""
    while True:
        try:
            await tick()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Scheduler tick failed")
        await asyncio.sleep(interval_seconds)
