import urllib.parse

from app.core.security import SESSION_COOKIE, decrypt
from app.models import Post, User
from app.services import oauth
from app.tests.conftest import ORIGIN, signed_in


def qs(url):
    return dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))


async def start(client, provider, nxt="/settings"):
    r = await client.get(f"/api/v1/auth/{provider}/start", params={"next": nxt})
    assert r.status_code == 303
    return qs(r.headers["location"])


async def test_linkedin_sign_in_flow(client, monkeypatch, db):
    q = await start(client, "linkedin")
    assert q["scope"] == oauth.LINKEDIN_SCOPES and q["redirect_uri"] == "http://localhost:5173/api/v1/auth/linkedin/callback"

    async def fake(code):
        assert code == "c1"
        return {"sub": "li-1", "name": "Ann", "email": "a@example.com", "email_verified": True, "access_token": "t", "expires_in": 60}
    monkeypatch.setattr(oauth, "linkedin_sign_in", fake)
    r = await client.get("/api/v1/auth/linkedin/callback", params={"state": q["state"], "code": "c1"})
    assert r.status_code == 303 and r.headers["location"] == "/settings"
    cookie = r.headers["set-cookie"]
    assert "HttpOnly" in cookie and "samesite=lax" in cookie.lower()
    me = (await client.get("/api/v1/account")).json()
    assert me["name"] == "Ann" and me["linkedin_connected"] and not me["has_gemini_key"]


async def test_callback_rejects_wrong_state_and_open_redirect(client, monkeypatch):
    await start(client, "linkedin")
    r = await client.get("/api/v1/auth/linkedin/callback", params={"state": "forged", "code": "c"})
    assert r.headers["location"].startswith("/signin?error=")  # login CSRF: state must match our cookie
    assert (await client.get("/api/v1/auth/linkedin/callback", params={"state": "forged", "code": "c"})).headers["location"].startswith("/signin?error=")
    q = await start(client, "linkedin", nxt="//evil.example")
    monkeypatch.setattr(oauth, "linkedin_sign_in", lambda code: _info())
    r = await client.get("/api/v1/auth/linkedin/callback", params={"state": q["state"], "code": "c"})
    assert r.headers["location"] == "/"  # //evil.example was replaced


async def _info():
    return {"sub": "li-9", "name": "B", "email": None, "email_verified": False, "access_token": "t", "expires_in": 60}


async def test_google_flow_uses_pkce_and_nonce(client, monkeypatch):
    q = await start(client, "google", nxt="/")
    assert q["code_challenge_method"] == "S256" and q["nonce"]
    seen = {}

    async def fake(code, verifier, nonce):
        seen.update(verifier=verifier, nonce=nonce)
        return {"sub": "g-1", "name": "G", "email": "g@example.com", "email_verified": True}
    monkeypatch.setattr(oauth, "google_sign_in", fake)
    r = await client.get("/api/v1/auth/google/callback", params={"state": q["state"], "code": "c"})
    assert r.status_code == 303 and r.headers["location"] == "/" and seen["nonce"] == q["nonce"]
    assert oauth.b64url(__import__("hashlib").sha256(seen["verifier"].encode()).digest()) == q["code_challenge"]


def test_google_claims_checks():
    import json

    import pytest
    tok = lambda **c: "h." + oauth.b64url(json.dumps({"iss": "https://accounts.google.com", "aud": "g-id.apps.googleusercontent.com",
                                                       "exp": 2_000_000_000, "nonce": "n", "sub": "s", "email_verified": True, **c}).encode()) + ".s"
    assert oauth.google_claims(tok(), "n", now=1)["sub"] == "s"
    for bad, nonce in ((tok(aud="x"), "n"), (tok(exp=1), "n"), (tok(), "other"), ("junk", "n")):
        with pytest.raises(ValueError):
            oauth.google_claims(bad, nonce, now=10)


async def test_account_requires_session(client):
    assert (await client.get("/api/v1/account")).status_code == 401


async def test_gemini_key_stored_encrypted_and_csrf(client, make_user, db):
    u = await make_user()
    signed_in(client, u)
    key = "AIzaSyTESTKEY-0123456789abcd"
    assert (await client.put("/api/v1/account/gemini-key", json={"key": key})).status_code == 403  # no Origin
    assert (await client.put("/api/v1/account/gemini-key", json={"key": key}, headers={"Origin": "https://evil.example"})).status_code == 403
    assert (await client.put("/api/v1/account/gemini-key", json={"key": key}, headers=ORIGIN)).status_code == 204
    await db.refresh(u)
    assert u.gemini_key_enc and key not in u.gemini_key_enc and decrypt(u.gemini_key_enc) == key
    me = (await client.get("/api/v1/account")).json()
    assert me["has_gemini_key"] and me["gemini_key_hint"] == "abcd" and key not in str(me)


async def test_timezone_validated(client, make_user):
    signed_in(client, await make_user())
    assert (await client.patch("/api/v1/account", json={"timezone": "Mars/Base"}, headers=ORIGIN)).status_code == 422
    assert (await client.patch("/api/v1/account", json={"timezone": "Asia/Calcutta"}, headers=ORIGIN)).json()["timezone"] == "Asia/Calcutta"
    assert (await client.patch("/api/v1/account", json={"timezone": "Asia/Kolkata"}, headers=ORIGIN)).json()["timezone"] == "Asia/Kolkata"


async def test_signout_everywhere_revokes_old_sessions(client, make_user):
    u = await make_user()
    signed_in(client, u)
    old = client.cookies.get(SESSION_COOKIE)
    assert (await client.post("/api/v1/auth/signout-everywhere", headers=ORIGIN)).status_code == 204
    client.cookies.set(SESSION_COOKIE, old)
    assert (await client.get("/api/v1/account")).status_code == 401


async def test_delete_account_removes_everything(client, make_user, db):
    u = await make_user()
    db.add(Post(user_id=u.id, text="hi"))
    await db.commit()
    signed_in(client, u)
    assert (await client.delete("/api/v1/account", headers=ORIGIN)).status_code == 204
    from sqlalchemy import func, select
    users = (await db.execute(select(func.count()).select_from(User))).scalar_one()
    posts = (await db.execute(select(func.count()).select_from(Post))).scalar_one()
    assert (users, posts) == (0, 0), (users, posts)


async def test_unknown_host_refused(client):
    assert (await client.get("/api/health", headers={"Host": "attacker.example"})).status_code == 400
