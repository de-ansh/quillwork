"""Account linking: the rules that decide whose account a LinkedIn or Google sign-in lands in."""
import pytest
from sqlalchemy import func, select

from app.core.security import decrypt
from app.models import LinkedInConnection, Profile, User
from app.services.accounts import AccountConflict, sign_in_google, sign_in_linkedin


def li(sub="li-1", email="a@example.com", verified=True, token="tok-1"):
    return {"sub": sub, "name": "Ann", "email": email, "email_verified": verified, "access_token": token, "expires_in": 5_184_000}


def g(sub="g-1", email="a@example.com", verified=True):
    return {"sub": sub, "name": "Ann G", "email": email, "email_verified": verified}


async def count(db, model):
    return (await db.execute(select(func.count()).select_from(model))).scalar_one()


async def test_new_linkedin_user_gets_profile_and_encrypted_token(db):
    u = await sign_in_linkedin(db, li())
    conn = await db.get(LinkedInConnection, u.id)
    assert u.email == "a@example.com" and u.linkedin_sub == "li-1" and await db.get(Profile, u.id)
    assert conn.access_token_enc != "tok-1" and decrypt(conn.access_token_enc) == "tok-1"


async def test_same_linkedin_returns_same_user_and_refreshes_token(db):
    u1 = await sign_in_linkedin(db, li())
    u2 = await sign_in_linkedin(db, li(token="tok-2"))
    assert u1.id == u2.id and await count(db, User) == 1
    assert decrypt((await db.get(LinkedInConnection, u1.id)).access_token_enc) == "tok-2"


async def test_google_links_to_linkedin_user_by_verified_email(db):
    u = await sign_in_linkedin(db, li())
    assert (await sign_in_google(db, g())).id == u.id and await count(db, User) == 1


async def test_unverified_email_never_links(db):
    """Someone who registers your address at a provider without verifying it must not get your account."""
    u = await sign_in_linkedin(db, li())
    other = await sign_in_google(db, g(sub="g-evil", verified=False))
    assert other.id != u.id and other.email is None and await count(db, User) == 2


async def test_connecting_linkedin_while_signed_in_with_google(db):
    me = await sign_in_google(db, g(email="me@example.com"))
    assert (await sign_in_linkedin(db, li(email="other@example.com"), current=me)).id == me.id
    assert me.email == "me@example.com"  # connecting never changes the account's email


async def test_linkedin_owned_by_someone_else_is_refused(db):
    await sign_in_linkedin(db, li(sub="li-taken", email="x@example.com"))
    me = await sign_in_google(db, g(email="me@example.com"))
    with pytest.raises(AccountConflict):
        await sign_in_linkedin(db, li(sub="li-taken", email="x@example.com"), current=me)
