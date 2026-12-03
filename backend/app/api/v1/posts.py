from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.schemas import ActionIn, ActionResult, PostOut
from app.core.database import get_db
from app.core.deps import current_user
from app.core.security import same_origin
from app.models import Post, User
from app.services import posts as svc

router = APIRouter(prefix="/posts", tags=["posts"])
Action = Literal["approve", "save", "skip", "regenerate", "post_now", "x", "save_x", "image", "image_remove", "reschedule"]


async def owned(db: AsyncSession, user: User, post_id: int, lock: bool = False) -> Post:
    """The user's own post, or 404 (never 403: other users' ids don't exist as far as they can tell)."""
    q = select(Post).where(Post.id == post_id, Post.user_id == user.id)
    post = (await db.execute(q.with_for_update() if lock else q)).scalar_one_or_none()
    if not post:
        raise HTTPException(404, "Post not found")
    return post


@router.get("", response_model=list[PostOut])
async def list_posts(view: Literal["todo", "history"] = "todo", user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    q = select(Post).where(Post.user_id == user.id)
    if view == "todo":
        q = q.where(Post.status.in_(svc.EDITABLE)).order_by(Post.slot)
    else:
        q = q.where(Post.status.not_in(svc.EDITABLE)).order_by(Post.slot.desc().nulls_last()).limit(50)
    return [PostOut.of(p) for p in (await db.execute(q)).scalars()]


@router.get("/{post_id}", response_model=PostOut)
async def get_post(post_id: int, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    return PostOut.of(await owned(db, user, post_id))


@router.post("/{post_id}/{action}", dependencies=[Depends(same_origin)], response_model=ActionResult)
async def act(post_id: int, action: Action, body: ActionIn | None = None, user: User = Depends(current_user),
              db: AsyncSession = Depends(get_db)):
    body = body or ActionIn()
    post = await owned(db, user, post_id, lock=True)  # locked: the scheduler can't publish it mid-edit
    msg = await svc.act(db, user, post, action, body.text, body.feedback, body.x_text, body.slot, body.local_slot)
    await db.refresh(post)
    return ActionResult(message=msg, post=PostOut.of(post))


@router.get("/{post_id}/image")
async def image(post_id: int, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    path = svc.image_path(await owned(db, user, post_id))
    if not path or not path.is_file():
        raise HTTPException(404, "No image")
    return FileResponse(path, headers={"Cache-Control": "private, max-age=86400"})
