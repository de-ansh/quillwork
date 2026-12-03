"""Tests run against the quillwork_test Postgres database (backend/docker-compose.yml) and never touch the internet."""
import ipaddress
import os
import socket

from cryptography.fernet import Fernet

os.environ.update({
    "DATABASE_URL": os.environ.get("TEST_DATABASE_URL", "postgresql+asyncpg://quillwork:quillwork@localhost:5433/quillwork_test"),
    "SECRET_KEY": "test-secret", "ENCRYPTION_KEY": Fernet.generate_key().decode(), "PUBLIC_URL": "http://localhost:5173",
    "LINKEDIN_CLIENT_ID": "li-id", "LINKEDIN_CLIENT_SECRET": "li-secret",
    "GOOGLE_CLIENT_ID": "g-id.apps.googleusercontent.com", "GOOGLE_CLIENT_SECRET": "g-secret",
    "DEFAULT_GEMINI_API_KEY": "",
    "SCHEDULER_ENABLED": "false",
})

import httpx
import pytest
from sqlalchemy import text

from app.core.database import Base, SessionLocal, engine
from app.core.security import SESSION_COOKIE, make_session
from app.main import app
from app.models import Profile, User

_real_connect = socket.socket.connect


def _local_only(self, address):
    host = address[0] if isinstance(address, tuple) else None
    if host:
        try:
            ip = ipaddress.ip_address(host)
        except ValueError:
            ip = None
        if ip is None or not (ip.is_loopback or ip.is_private):
            raise RuntimeError(f"Test tried to reach {address}: mock it")
    return _real_connect(self, address)


socket.socket.connect = _local_only
ORIGIN = {"Origin": "http://localhost:5173"}


@pytest.fixture(scope="session", autouse=True)
async def schema():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()


@pytest.fixture(autouse=True)
async def clean():
    yield
    async with engine.begin() as conn:
        await conn.execute(text("TRUNCATE " + ", ".join(t.name for t in Base.metadata.sorted_tables) + " RESTART IDENTITY CASCADE"))


@pytest.fixture
async def db():
    async with SessionLocal() as s:
        yield s


@pytest.fixture
async def client():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


@pytest.fixture
def make_user(db):
    async def make(**kw) -> User:
        u = User(name=kw.pop("name", "Test"), profile=Profile(), **kw)
        db.add(u)
        await db.commit()
        return u
    return make


def signed_in(client: httpx.AsyncClient, user: User) -> httpx.AsyncClient:
    client.cookies.set(SESSION_COOKIE, make_session(user.id, user.session_version))
    return client
