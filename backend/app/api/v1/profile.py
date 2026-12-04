from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.schemas import PostOut
from app.core.database import get_db
from app.core.deps import current_user
from app.core.security import same_origin
from app.models import Post, Profile, User
from app.services.resume import extract_profile_from_resume
from app.services.schedule import DAYS, check_schedule, upcoming_slots

router = APIRouter(tags=["profile"])


class ProfileIO(BaseModel):
    about: str = Field("", max_length=5000)
    voice: str = Field("", max_length=2000)
    audience: str = Field("", max_length=2000)
    formatting: str = Field("", max_length=2000)
    hashtags: str = Field("", max_length=1000)
    avoid: str = Field("", max_length=2000)
    topics: list[str] = Field(default_factory=list, max_length=50)
    days: list[str] = Field(default_factory=list, max_length=7)
    times: list[str] = Field(default_factory=list, max_length=10)
    draft_hours_ahead: int = 24
    auto_suggest_ideas: bool = True
    link_in_comment: bool = False
    model: str = Field("gemini-3.8-flash", max_length=100)
    image_model: str = Field("gemini-3.1-flash-image", max_length=100)


FIELDS = list(ProfileIO.model_fields)


@router.get("/profile", response_model=ProfileIO)
async def get_profile(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    p = await db.get(Profile, user.id)
    return ProfileIO(**{k: getattr(p, k) for k in FIELDS})


@router.put("/profile", dependencies=[Depends(same_origin)], response_model=ProfileIO)
async def put_profile(body: ProfileIO, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    body.topics = [t.strip()[:200] for t in body.topics if t.strip()]
    body.days = [d for d in DAYS if d in body.days]  # canonical order
    body.times = sorted({t.strip() for t in body.times if t.strip()})
    if not body.topics:
        raise HTTPException(422, "Add at least one topic")
    # No days and no times yet is allowed (a new user fills in their profile first; nothing is posted until they pick a
    # schedule). Once either is given, the whole schedule must be valid.
    if (body.days or body.times) and (err := check_schedule(body.days, body.times, body.draft_hours_ahead)):
        raise HTTPException(422, err)
    p = await db.get(Profile, user.id)
    for k in FIELDS:
        setattr(p, k, getattr(body, k))
    await db.commit()
    return body


class ResumeIn(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content_base64: str = Field(min_length=1, max_length=7_500_000)


class ResumeProfileOut(BaseModel):
    about: str
    voice: str
    audience: str
    formatting: str
    hashtags: str
    avoid: str
    topics: list[str]


@router.post("/profile/from-resume", dependencies=[Depends(same_origin)], response_model=ResumeProfileOut)
async def profile_from_resume(body: ResumeIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    profile = await db.get(Profile, user.id)
    model = profile.model if profile else "gemini-3.8-flash"
    extracted = await extract_profile_from_resume(user, model, body.filename, body.content_base64)
    return ResumeProfileOut(**extracted)


@router.get("/calendar")
async def calendar(weeks: int = Query(5, ge=1, le=8), offset: int = Query(0, ge=-52, le=52), user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    """Days from Monday of this week (moved by `offset` weeks) in the user's time zone, each with its posts and open future slots."""
    zone, now = ZoneInfo(user.timezone), datetime.now(UTC)
    local_now = now.astimezone(zone)
    start = local_now.date() - timedelta(days=local_now.weekday()) + timedelta(weeks=offset)
    days: dict[date, list] = {start + timedelta(days=d): [] for d in range(weeks * 7)}
    first = datetime.combine(start, datetime.min.time(), tzinfo=zone)
    end = datetime.combine(start + timedelta(weeks=weeks), datetime.min.time(), tzinfo=zone)
    taken = set()
    for p in (await db.execute(select(Post).where(Post.user_id == user.id, Post.slot >= first, Post.slot < end))).scalars():
        local = p.slot.astimezone(zone)
        if local.date() in days:
            days[local.date()].append({"time": local.strftime("%H:%M"), "status": p.status, "post_id": p.id, "post": PostOut.of(p),
                                       "label": (p.idea or p.topic or (p.text or "").split("\n")[0])[:80]})
            taken.add(p.slot)
    prof = await db.get(Profile, user.id)
    for slot in upcoming_slots(prof.days, prof.times, user.timezone, now, horizon_days=(end.date() - local_now.date()).days):
        local = slot.astimezone(zone)
        if local.date() in days and slot not in taken:
            days[local.date()].append({"time": local.strftime("%H:%M"), "status": "open", "post_id": None, "post": None,
                                       "label": f"Drafted {prof.draft_hours_ahead}h before"})
    return {"timezone": user.timezone, "today": local_now.date().isoformat(),
            "days": [{"date": d.isoformat(), "entries": sorted(e, key=lambda x: x["time"])} for d, e in days.items()]}
