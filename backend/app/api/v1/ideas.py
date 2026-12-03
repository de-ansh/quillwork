from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.schemas import PostOut
from app.core.database import get_db
from app.core.deps import current_user
from app.core.security import same_origin
from app.models import Feedback, Idea, Post, User
from app.services import posts as svc

router = APIRouter(tags=["ideas"])


class NextDraftOut(BaseModel):
    ready: bool
    blockers: list[str]
    warnings: list[str]
    next_slot: datetime | None
    draft_at: datetime | None
    source: str
    preview: str | None
    queued_ideas: int
    auto_suggest_ideas: bool
    draft_hours_ahead: int


class IdeaOut(BaseModel):
    id: int
    text: str
    created_at: datetime


class IdeasIn(BaseModel):
    text: str = Field(min_length=1, max_length=20_000)  # one idea per line


class DraftIn(BaseModel):
    idea: str = Field(min_length=1, max_length=2000)
    slot: datetime | None = None
    local_slot: str | None = Field(None, max_length=32)


@router.get("/ideas/next", response_model=NextDraftOut)
async def next_draft(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    return NextDraftOut(**await svc.next_draft_status(db, user))


@router.get("/ideas", response_model=list[IdeaOut])
async def list_ideas(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(Idea).where(Idea.user_id == user.id).order_by(Idea.id))).scalars()
    return [IdeaOut(id=i.id, text=i.text, created_at=i.created_at) for i in rows]


@router.post("/ideas", dependencies=[Depends(same_origin)])
async def queue(body: IdeasIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    n = await svc.queue_ideas(db, user, body.text)
    if not n:
        raise HTTPException(422, "Idea is empty")
    return {"queued": n}


@router.delete("/ideas/{idea_id}", dependencies=[Depends(same_origin)], status_code=204)
async def delete_idea(idea_id: int, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    if not await svc.forget(db, Idea, user, idea_id):
        raise HTTPException(404, "Idea not found")


@router.post("/ideas/draft", dependencies=[Depends(same_origin)], response_model=PostOut)
async def draft_now(body: DraftIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    """Write a draft from an idea for a chosen slot or the next free default slot."""
    if body.slot is not None or body.local_slot:
        slot = svc.parse_target_slot(user, slot=body.slot, local_slot=body.local_slot)
        if (await db.execute(select(Post.id).where(Post.user_id == user.id, Post.slot == slot).limit(1))).first():
            raise HTTPException(409, "Another post is already scheduled for that date and time")
    else:
        slot = await svc.next_free_slot(db, user)
        if not slot:
            raise HTTPException(409, "No free slot in the next 30 days: add days or times in Settings")
    return PostOut.of(await svc.insert_draft(db, user, slot, idea=body.idea.strip()))


@router.post("/ideas/suggest", dependencies=[Depends(same_origin)])
async def suggest(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    return {"ideas": await svc.suggest_ideas(db, user)}


@router.get("/feedback")
async def list_feedback(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(Feedback).where(Feedback.user_id == user.id).order_by(Feedback.id.desc()))).scalars()
    return [{"id": f.id, "text": f.text} for f in rows]


@router.delete("/feedback/{feedback_id}", dependencies=[Depends(same_origin)], status_code=204)
async def forget_feedback(feedback_id: int, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    if not await svc.forget(db, Feedback, user, feedback_id):
        raise HTTPException(404, "Feedback not found")
