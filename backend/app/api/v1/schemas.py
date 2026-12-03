from datetime import datetime

from pydantic import BaseModel, Field

from app.models import Post


class PostOut(BaseModel):
    id: int
    slot: datetime | None
    status: str
    idea: str | None
    topic: str | None
    text: str | None
    x_text: str | None
    has_image: bool
    image_url: str | None  # changes whenever the image does, so browsers never show a stale one
    error: str | None
    linkedin_url: str | None
    published_at: datetime | None

    @classmethod
    def of(cls, p: Post) -> "PostOut":
        return cls(id=p.id, slot=p.slot, status=p.status, idea=p.idea, topic=p.topic, text=p.text, x_text=p.x_text,
                   has_image=bool(p.image), image_url=f"/api/v1/posts/{p.id}/image?v={p.image}" if p.image else None, error=p.error, published_at=p.published_at,
                   linkedin_url=f"https://www.linkedin.com/feed/update/{p.linkedin_id}/" if p.linkedin_id else None)


class ActionResult(BaseModel):
    message: str
    post: PostOut


class ActionIn(BaseModel):
    text: str | None = Field(None, max_length=20_000)  # a size guard only; the 3000-character rule (with its message) is in services/posts.py
    feedback: str | None = Field(None, max_length=500)
    x_text: str | None = Field(None, max_length=280)
    slot: datetime | None = None
    local_slot: str | None = Field(None, max_length=32)
