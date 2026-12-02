import asyncio
from contextlib import asynccontextmanager, suppress
from urllib.parse import urlparse

from fastapi import APIRouter, FastAPI
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.v1 import account, auth, errors, ideas, posts, profile, slack
from app.core.config import get_settings
from app.services import scheduler


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    task = None
    if settings.scheduler_enabled:
        task = asyncio.create_task(scheduler.run_forever(settings.scheduler_interval_seconds))
    try:
        yield
    finally:
        if task is not None:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task


app = FastAPI(title="Quillwork", docs_url="/api/docs", redoc_url=None, openapi_url="/api/openapi.json", lifespan=lifespan)
# Only our own host names: a DNS-rebinding page can't read the API.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=sorted({"localhost", "127.0.0.1", urlparse(get_settings().public_url).hostname}))

api = APIRouter(prefix="/api/v1")
api.include_router(auth.router)
api.include_router(account.router)
api.include_router(profile.router)
api.include_router(posts.router)
api.include_router(ideas.router)
api.include_router(slack.router)
app.include_router(api)
errors.install(app)


@app.get("/api/health")
async def health():
    return {"ok": True}
