import pytest

from app.core import security


def test_sign_rejects_tampering():
    s = security.sign("42:0:9999999999")
    assert security.unsign(s) == "42:0:9999999999"
    assert security.unsign(s[:-1] + ("0" if s[-1] != "0" else "1")) is None
    assert security.unsign("42:0:9999999999.deadbeef") is None and security.unsign(None) is None


def test_session_expires_and_carries_version():
    s = security.make_session(7, 3, now=1000)
    assert security.read_session(s, now=2000) == (7, 3)
    assert security.read_session(s, now=1000 + 31 * 86400) is None
    assert security.read_session(security.sign("7:x:99999999999")) is None


def test_encryption_round_trip_and_wrong_key(monkeypatch):
    enc = security.encrypt("AIza-secret-key")
    assert enc != "AIza-secret-key" and security.decrypt(enc) == "AIza-secret-key"
    from cryptography.fernet import Fernet

    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "encryption_key", Fernet.generate_key().decode())
    with pytest.raises(ValueError, match="wrong ENCRYPTION_KEY"):
        security.decrypt(enc)
