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
from app.models import Idea, Post, Profile, User
from app.services import ai, posts
from app.services.schedule import check_schedule, upcoming_slots

logger = logging.getLogger(__name__)

GRACE = timedelta(hours=6)  # how late an approved post may still go out automatically
SCHEDULER_LOCK_ID = 748_291_042  # Postgres advisory lock id so concurrent workers never double-run a tick


@dataclass(frozen=True)
class TickResult:
    drafted: int = 0
    published: int = 0
    failed: int = 0
    missed: int = 0
    skipped_lock: bool = False


def _zone(tz: str) -> ZoneInfo:
    try:
        return ZoneInfo(tz)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def _pretty_slot(slot: datetime, tz: str) -> str:
    local = slot.astimezone(_zone(tz))
    return f"{local:%a} {local.day} {local:%b}, {local:%H:%M}"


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
                    await posts.insert_draft(db, user, slot)
                    drafted += 1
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
                await posts.publish(db, user, post)
                return post.status
            post.status = "failed"
            post.error = f"Quillwork was not running at {_pretty_slot(post.slot, user.timezone)}. Post now or Skip."
            await db.commit()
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
    if drafted or published or failed or missed:
        logger.info("Scheduler tick: drafted=%s published=%s failed=%s missed=%s", drafted, published, failed, missed)
    return TickResult(drafted=drafted, published=published, failed=failed, missed=missed)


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
