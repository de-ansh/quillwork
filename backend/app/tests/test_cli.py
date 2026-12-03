"""Tests for the operator CLI (set-gemini-key)."""
import io

import pytest

from app import cli
from app.core.security import decrypt


async def test_cli_set_gemini_key_by_email_and_user_id(make_user, db):
    ann = await make_user(name="Ann", email="ann@example.com")
    bob = await make_user(name="Bob", email="bob@example.com")

    key_a = "AIza-ann-secret-key-1234"
    uid, hint = await cli.set_gemini_key(key_a, email="  ANN@Example.com ")
    assert uid == ann.id and hint == "1234"

    await db.refresh(ann)
    await db.refresh(bob)
    assert decrypt(ann.gemini_key_enc) == key_a
    assert bob.gemini_key_enc is None

    key_b = "AIza-bob-secret-key-5678"
    uid_b, hint_b = await cli.set_gemini_key(key_b, user_id=bob.id)
    assert uid_b == bob.id and hint_b == "5678"

    await db.refresh(bob)
    assert decrypt(bob.gemini_key_enc) == key_b


async def test_cli_set_gemini_key_validation_and_missing_user(make_user):
    u = await make_user(email="ann@example.com")

    with pytest.raises(ValueError, match="20 to 200"):
        await cli.set_gemini_key("short", email="ann@example.com")

    with pytest.raises(LookupError, match="User not found"):
        await cli.set_gemini_key("AIza-valid-length-key-1234", email="missing@example.com")

    with pytest.raises(ValueError, match="exactly one"):
        await cli.set_gemini_key("AIza-valid-length-key-1234", email="ann@example.com", user_id=u.id)


def test_cli_main_reads_prompt_or_stdin_and_never_prints_secret(monkeypatch, capsys):
    secret = "AIza-super-secret-key-9999"

    async def fake_set(key, *, email=None, user_id=None):
        assert key == secret and email == "friend@example.com" and user_id is None
        return 7, "9999"

    monkeypatch.setattr(cli, "set_gemini_key", fake_set)
    monkeypatch.setattr(cli.getpass, "getpass", lambda _prompt="": secret)
    assert cli.main(["set-gemini-key", "--email", "friend@example.com"]) == 0
    out = capsys.readouterr().out
    assert "user_id=7" in out and "...9999" in out and secret not in out

    monkeypatch.setattr(cli.sys, "stdin", io.StringIO(secret + "\n"))
    assert cli.main(["set-gemini-key", "--email", "friend@example.com", "--stdin"]) == 0


def test_cli_main_returns_nonzero_on_error(monkeypatch, capsys):
    async def fail_set(key, *, email=None, user_id=None):
        raise LookupError("User not found")

    monkeypatch.setattr(cli, "set_gemini_key", fail_set)
    monkeypatch.setattr(cli.getpass, "getpass", lambda _prompt="": "AIza-valid-length-key-1234")
    assert cli.main(["set-gemini-key", "--user-id", "999"]) == 1
    assert "User not found" in capsys.readouterr().err
