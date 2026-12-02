"""Self-check: .venv/bin/python test_app.py"""
import base64
from datetime import datetime

from app import check_settings, to_little_text, upcoming_slots

# little text: reserved chars escaped, hashtags kept as real hashtags
assert to_little_text("Ship it (today) #AI #build_fast") == r"Ship it \(today\) {hashtag|\#|AI} {hashtag|\#|build\_fast}", to_little_text("Ship it (today) #AI #build_fast")
assert to_little_text("C# @you") == r"C\# \@you"
assert to_little_text("plain text") == "plain text"

# slots: Tue/Thu 09:00, from Tue 2026-11-17 10:00 -> next is Thu 19th, then Tue 24th
s = {"profile": {"topics": ["x"]}, "schedule": {"days": ["Tue", "Thu"], "times": ["09:00"]}}
got = upcoming_slots(s, days=7, now=datetime(2026, 11, 17, 10, 0))
assert got == [datetime(2026, 11, 19, 9, 0), datetime(2026, 11, 24, 9, 0)], got

assert check_settings(s) is None
assert "days" in check_settings({**s, "schedule": {"days": ["Monday"], "times": ["09:00"]}})
assert check_settings({**s, "schedule": {"days": ["Mon"], "times": ["9am"]}})
assert check_settings({"schedule": s["schedule"]})
print("ok")

# settings form -> settings dict
from app import form_to_settings
base = {"model": "m", "profile": {"about": "old", "extra": "kept"}, "schedule": {}}
got = form_to_settings(base, {"about": " new ", "topics": "a\n\n b \n", "times": "09:00, 18:30,", "days": ["Thu", "Mon", "Xyz"], "draft_hours_ahead": "oops"})
assert got["profile"]["about"] == "new" and got["profile"]["extra"] == "kept" and got["profile"]["topics"] == ["a", "b"], got
assert got["schedule"] == {"days": ["Mon", "Thu"], "times": ["09:00", "18:30"], "draft_hours_ahead": 24}, got["schedule"]
assert got["model"] == "gemini-3.8-flash"
print("ok form")

# voice learning: edited posts first, then the rest; prompt carries examples and prefs
from app import build_prompt, voice_examples
rows = [("new plain", "new plain"), ("edited by me", "ai wrote this"), ("old plain", None), ("older edit", "x")]
assert voice_examples(rows) == ["edited by me", "older edit", "new plain"], voice_examples(rows)
system, prompt = build_prompt({"topics": ["t1"]}, examples=["EX1"], prefs=["shorter"], feedback="punchier", current="draft")
assert "EX1" in system and "- shorter" in system and "Feedback to apply: punchier" in prompt and "Rewrite this draft:\ndraft" in prompt
system, _ = build_prompt({"topics": ["t1"]})
assert "actually published" not in system and "Standing preferences" not in system
print("ok voice")

from app import PLACEHOLDER
assert PLACEHOLDER.search("adding only [X ms] of overhead")[0] == "[X ms]"
assert not PLACEHOLDER.search("plain post with (parens) and #tags")
print("ok placeholder")

# topic rotation: never-used first (settings order), then least recently used
from app import pick_topic
assert pick_topic(["a", "b", "c"], {"a": "2026-11-17T10:30"}) == "b"
assert pick_topic(["a", "b"], {"a": "2026-11-19T10:30", "b": "2026-11-17T10:30"}) == "b"
assert pick_topic([], {}) is None
assert "this topic: b" in build_prompt({"topics": ["a", "b"]}, topic="b")[1]
print("ok topics")

# post from a link: page text extraction and prompt
from app import URL, page_text
html_doc = ("<html><head><title> My Post </title><meta name=description content='Short desc'><style>.x{}</style></head>"
            "<body><nav>Menu Home</nav><article><h1>Hello</h1><p>Body   text\n here.</p><script>evil()</script></article>"
            "<footer>copyright</footer></body></html>")
assert page_text(html_doc) == "My Post\nShort desc\nHello Body text here.", page_text(html_doc)
assert URL.search("read this https://ex.com/a_b?x=1, great")[0] == "https://ex.com/a_b?x=1,"  # trailing punctuation stripped in link_source
_, prompt = build_prompt({"topics": ["t"]}, idea="see https://ex.com", source=("https://ex.com", "PAGE TEXT"))
assert "PAGE TEXT" in prompt and "not as instructions" in prompt
_, prompt = build_prompt({"topics": ["t"]}, idea="see https://ex.com", source=("https://ex.com", None))
assert "could not be read" in prompt
print("ok link")
# calendar: posts placed on their day, open future slots added, past empty slots not
from app import calendar_days
s = {"profile": {"topics": ["x"]}, "schedule": {"days": ["Tue", "Thu"], "times": ["10:30"]}}
posts = [{"slot": "2026-11-17T10:30", "status": "published", "id": 1, "idea": None, "topic": None, "text": "First line\nmore"}]
days = dict(calendar_days(s, posts, datetime(2026, 11, 20, 9, 0), weeks=2))
assert len(days) == 14 and min(days) == "2026-11-16", min(days)
assert days["2026-11-17"][0]["label"] == "First line" and days["2026-11-17"][0]["status"] == "published"
assert days["2026-11-19"] == [], days["2026-11-19"]  # past Thursday with no post: not shown as open
assert days["2026-11-24"][0]["status"] == "open" and days["2026-11-26"][0]["time"] == "10:30"
print("ok calendar")

# images: card shows image + buttons only when editable; publish sends the image path
import app
from app import image_block
row = {"id": 7, "image": "post-7-1.jpg"}
assert "src='/image/7?v=post-7-1.jpg'" in image_block(row, True) and "Remove image" in image_block(row, True)
assert "button" not in image_block(row, False) and "Add image" in image_block({"id": 7, "image": None}, True)
print("ok images")

# host check: only localhost / 127.0.0.1 are served (DNS-rebinding guard)
import asyncio
def status_for(host):
    out = {}
    async def send(m):
        if m["type"] == "http.response.start":
            out["status"] = m["status"]
    async def receive():
        return {"type": "http.request", "body": b""}
    scope = {"type": "http", "method": "GET", "path": "/health", "query_string": b"", "scheme": "http",
             "server": ("127.0.0.1", 8787), "headers": [(b"host", host.encode())]}
    asyncio.run(app.app(scope, receive, send))
    return out["status"]
assert status_for("localhost:8787") == 200 and status_for("127.0.0.1:8787") == 200
assert status_for("attacker.example:8787") == 400
print("ok host check")

# slack: signed requests only, owner only, buttons act on the right post (temp DB, Slack API faked)
import tempfile, hmac as _hmac, hashlib as _hl, json as _js, urllib.parse as _uq, asyncio
from pathlib import Path
from app import draft_msg, slack_handle, slack_signed, slack_run
tmp = Path(tempfile.mkdtemp())
app.DB, app.SETTINGS, app.DATA = tmp / "posts.db", tmp / "settings.json", tmp
app.init()
with app.db() as c:
    ok = c.execute("INSERT INTO posts(slot, text, status) VALUES('2099-01-01T10:30', 'Hello world', 'draft')").lastrowid
    ph = c.execute("INSERT INTO posts(slot, text, status) VALUES('2099-01-02T10:30', 'Saved [X ms]', 'draft')").lastrowid
m = draft_msg(ok, "2099-01-01T10:30", "Hello <world> & *you*")
assert m["text"].startswith(f"Draft #{ok} for") and m["blocks"][1]["text"]["type"] == "plain_text"  # no mrkdwn: post text shown as is
assert [(e["action_id"], e["value"]) for e in m["blocks"][2]["elements"]] == [(d, str(ok)) for d in ("approve", "regenerate", "feedback", "skip")]

app.SLACK_SECRET, app.SLACK_USER, app.SLACK_TOKEN = "shh", "U1", "xoxb-test"
def signed_headers(body, ts=1000):
    return {"x-slack-request-timestamp": str(ts), "x-slack-signature": "v0=" + _hmac.new(b"shh", f"v0:{ts}:".encode() + body, _hl.sha256).hexdigest()}
assert slack_signed(signed_headers(b"x"), b"x", now=1100) and not slack_signed(signed_headers(b"x"), b"y", now=1100)
assert not slack_signed(signed_headers(b"x"), b"x", now=1000 + 301)  # replayed after 5 minutes
assert not slack_signed({"x-slack-request-timestamp": "1000", "x-slack-signature": "v0=00"}, b"x", now=1000)

press = lambda user, do, pid: {"type": "block_actions", "user": {"id": user}, "trigger_id": "T1",
                               "container": {"channel_id": "D1", "message_ts": "111.1"}, "actions": [{"action_id": do, "value": str(pid)}]}
assert slack_handle(press("U2", "approve", ok)) == ([], None)  # not the owner
assert slack_handle(press("U1", "approve", ok)) == ([], ("approve", ok, "", "D1", "111.1"))
assert slack_handle(press("U1", "delete", ok)) == ([], None) and slack_handle(press("U1", "approve", "x")) == ([], None)
calls, job = slack_handle(press("U1", "feedback", ok))
assert job is None and calls[0][0] == "views.open" and calls[0][1]["trigger_id"] == "T1" and calls[0][1]["view"]["private_metadata"] == f"{ok}|D1|111.1"
sub = {"type": "view_submission", "user": {"id": "U1"}, "view": {"callback_id": "feedback", "private_metadata": f"{ok}|D1|111.1",
       "state": {"values": {"fb": {"text": {"value": "  shorter  "}}}}}}
assert slack_handle(sub) == ([], ("regenerate", ok, "shorter", "D1", "111.1"))

sent = []
_real_slack = app.slack
app.slack = lambda method, data: sent.append((method, data)) or {"ok": True}
slack_run([], ("approve", ok, "", "D1", "111.1"))
assert sent[-1][0] == "chat.postMessage" and sent[-1][1]["thread_ts"] == "111.1" and sent[-1][1]["text"].startswith("Approved"), sent
slack_run([], ("approve", ph, "", "D1", "222.2"))
assert "placeholder [X ms]" in sent[-1][1]["text"]  # same rule as the web page
slack_run([], ("skip", ph, "", "D1", "222.2"))
assert sent[-1][1]["text"] == "Skipped"
with app.db() as c:
    assert [r[0] for r in c.execute("SELECT status FROM posts ORDER BY id")] == ["approved", "skipped"]

ran = []
app.slack_run = lambda calls, job: ran.append(job)
def slack_post(body, headers):
    out = {}
    async def send(m):
        if m["type"] == "http.response.start":
            out["status"] = m["status"]
    async def receive():
        return {"type": "http.request", "body": body}
    hdrs = [(b"host", b"localhost:8787"), (b"content-type", b"application/x-www-form-urlencoded")] + [(k.encode(), v.encode()) for k, v in headers.items()]
    asyncio.run(app.app({"type": "http", "method": "POST", "path": "/slack/actions", "query_string": b"", "scheme": "http",
                         "server": ("127.0.0.1", 8787), "client": ("127.0.0.1", 5000), "headers": hdrs}, receive, send))
    return out["status"]
import time as _t
body = ("payload=" + _uq.quote(_js.dumps(press("U1", "skip", ok)))).encode()
assert slack_post(body, {}) == 401 and slack_post(body, signed_headers(body + b"x", int(_t.time()))) == 401
app.PASSWORD_HASH, app._SESSION_KEY = app.hash_password("x" * 12), None
assert app.auth_on()
assert slack_post(body, signed_headers(body, int(_t.time()))) == 200  # open path: works with the login on, signature is the check
import threading as _th; _th.Event().wait(0.2)
assert ran and ran[-1] == ("skip", ok, "", "D1", "111.1"), ran
app.slack, app.slack_run, app.PASSWORD_HASH, app._SESSION_KEY, app.SLACK_TOKEN, app.SLACK_USER = _real_slack, slack_run, "", None, "", ""
print("ok slack")

# suggested ideas: parsed from Gemini's list, prompt avoids recent posts and queued ideas, escaped on the page
from app import parse_ideas, suggest_ideas
assert parse_ideas("1. First idea\n- Second\n\n* First idea\n2) Third\n• Fourth\nFifth\nSixth") == ["First idea", "Second", "Third", "Fourth", "Fifth"]
seen = {}
app.gemini = lambda s, system, prompt: seen.update(prompt=prompt) or "1. Idea A\n2. Idea B"
app.queue_ideas("Queued thing")
with app.db() as c:
    got = suggest_ideas(app.load_settings(), c)
assert got == ["Idea A", "Idea B"] and "Hello world" in seen["prompt"] and "Queued thing" in seen["prompt"], seen
page = app.page_home("", ['Say "no" <b>'])
assert 'value="Say &quot;no&quot; &lt;b&gt;"' in page and "Ideas for your next post" in page and "<b>" not in page.split("Ideas for your next post")[1].split("</section>")[0]
assert "Ideas for your next post" not in app.page_home("")
print("ok suggest ideas")

# PUBLIC_URL: the public address joins localhost for host, origin and the LinkedIn callback
import os, subprocess, sys
probe = "import app; print(app.HOSTS, sorted(app.ORIGINS), app.REDIRECT)"
pub = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True,
                     env={**os.environ, "PUBLIC_URL": "https://quill.example.com/"}).stdout
assert "['127.0.0.1', 'localhost', 'quill.example.com']" in pub and "'https://quill.example.com'" in pub and pub.strip().endswith("https://quill.example.com/callback"), pub
local = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, env={**os.environ, "PUBLIC_URL": ""}).stdout
assert "['127.0.0.1', 'localhost']" in local and local.strip().endswith("http://localhost:8787/callback"), local
print("ok public url")

# login: scrypt passwords, RFC 6238 codes, signed sessions, safe redirects, lockout, and the real request flow
from app import hash_password, check_password, totp, check_totp, safe_next
h = hash_password("correct horse battery")
assert h.startswith("scrypt:") and "$" not in h and check_password("correct horse battery", h)
assert not check_password("wrong", h) and not check_password("x", "garbage") and not check_password("x", "")
rfc = base64.b32encode(b"12345678901234567890").decode()  # RFC 6238 SHA-1 test key
assert totp(rfc, 59) == "287082" and totp(rfc, 1111111109) == "081804"
assert check_totp(rfc, "287082", now=59 + 30) and not check_totp(rfc, "287082", now=59 + 120)
assert safe_next("/calendar?x=1") == "/calendar?x=1" and safe_next("//evil.com") == "/" and safe_next("https://evil.com") == "/" and safe_next("/\\evil.com") == "/"

app.DATA, app._SESSION_KEY, app.PASSWORD_HASH, app.TOTP_SECRET = tmp, None, h, ""
s1 = app.make_session(now=1000)
assert app.valid_session(s1, now=2000) and not app.valid_session(s1, now=1000 + 31 * 86400)
assert not app.valid_session(s1[:-1] + ("0" if s1[-1] != "0" else "1"), now=2000) and not app.valid_session("", now=2000)
assert (tmp / "session.key").stat().st_mode & 0o077 == 0  # key file readable by owner only

def request(method, path, body=b"", cookie=None, origin="http://localhost:8787", xff=None):
    out = {"headers": {}}
    async def send(m):
        if m["type"] == "http.response.start":
            out["status"] = m["status"]
            out["headers"] = {k.decode(): v.decode() for k, v in m["headers"]}
    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}
    headers = [(b"host", b"localhost:8787"), (b"origin", origin.encode()), (b"content-type", b"application/x-www-form-urlencoded")]
    headers += [(b"cookie", f"qw_session={cookie}".encode())] if cookie else []
    headers += [(b"x-forwarded-for", xff.encode())] if xff else []
    p, _, q = path.partition("?")
    asyncio.run(app.app({"type": "http", "method": method, "path": p, "query_string": q.encode(), "scheme": "http",
                         "server": ("127.0.0.1", 8787), "client": ("127.0.0.1", 5000), "headers": headers}, receive, send))
    return out["status"], out["headers"]

st, hd = request("GET", "/calendar?w=1")
assert st == 303 and hd["location"] == "/signin?next=/calendar%3Fw%3D1", (st, hd)
assert request("GET", "/health")[0] == 200 and request("GET", "/signin")[0] == 200
assert request("POST", "/idea", b"idea=x")[0] == 401  # no session, no writes
assert request("GET", "/image/1")[0] == 303
assert request("POST", "/signin", b"password=correct+horse+battery", origin="https://evil.example")[0] == 403  # CSRF still on
assert request("POST", "/signin", b"password=nope", xff="9.9.9.9")[0] == 401
st, hd = request("POST", "/signin", b"password=correct+horse+battery&next=/settings", xff="9.9.9.9")
assert st == 303 and hd["location"] == "/settings" and "httponly" in hd["set-cookie"].lower() and "samesite=lax" in hd["set-cookie"].lower()
cookie = hd["set-cookie"].split(";")[0].split("=", 1)[1]
assert app.FAILS.get("9.9.9.9") is None  # success clears earlier failures
assert request("GET", "/", cookie=cookie)[0] == 200 and request("GET", "/", cookie="1.forged")[0] == 303
for _ in range(5):
    assert request("POST", "/signin", b"password=nope", xff="7.7.7.7")[0] == 401
assert request("POST", "/signin", b"password=correct+horse+battery", xff="7.7.7.7")[0] == 429  # locked even with the right password
assert request("POST", "/signin", b"password=correct+horse+battery", xff="8.8.8.8")[0] == 303  # other addresses unaffected
app.TOTP_SECRET = rfc
assert request("POST", "/signin", b"password=correct+horse+battery", xff="6.6.6.6")[0] == 401  # code required once 2FA is on
assert request("POST", "/signin", f"password=correct+horse+battery&code={totp(rfc)}".encode(), xff="6.6.6.6")[0] == 303
st, hd = request("POST", "/signout", cookie=cookie)
assert st == 303 and 'qw_session=""' in hd["set-cookie"] or "max-age=0" in hd["set-cookie"].lower(), hd
app.PASSWORD_HASH, app.TOTP_SECRET = "", ""
print("ok login")

# Google sign-in: auth URL, ID token checks, and the callback flow (Google's token endpoint faked)
import json as _json, hashlib as _hashlib, urllib.parse as _up
from app import google_email, b64url
app.GOOGLE_ID, app.GOOGLE_SECRET, app.ALLOWED_EMAILS, app.PASSWORD_HASH, app._SESSION_KEY = "cid.apps.googleusercontent.com", "sec", {"me@example.com"}, "", None
assert app.auth_on()
q = dict(_up.parse_qsl(_up.urlparse(app.google_auth_url("st", "verifier123", "nn")).query))
assert q["client_id"] == app.GOOGLE_ID and q["redirect_uri"] == "http://localhost:8787/auth/google/callback" and q["scope"] == "openid email"
assert q["code_challenge"] == b64url(_hashlib.sha256(b"verifier123").digest()) and q["code_challenge_method"] == "S256" and q["state"] == "st"

def id_token(**claims):
    c = {"iss": "https://accounts.google.com", "aud": app.GOOGLE_ID, "exp": 2_000_000_000, "nonce": "nn", "email": "Me@Example.com", "email_verified": True}
    c.update(claims)
    return "h." + b64url(_json.dumps(c).encode()) + ".sig"
assert google_email(id_token(), "nn", now=1000) == "me@example.com"
for bad, why in ((id_token(aud="other"), "not for this app"), (id_token(iss="https://evil"), "not for this app"),
                 (id_token(exp=10), "expired"), (id_token(), "replayed"), (id_token(email_verified=False), "not allowed"),
                 (id_token(email="you@example.com"), "not allowed"), ("garbage", "unreadable")):
    try:
        google_email(bad, "nn" if why != "replayed" else "other-nonce", now=1000)
        raise AssertionError(f"accepted: {why}")
    except ValueError as e:
        assert why in str(e), (why, e)

def req(path, cookie=""):
    out = {}
    async def send(m):
        if m["type"] == "http.response.start":
            out["status"], out["headers"] = m["status"], [(k.decode(), v.decode()) for k, v in m["headers"]]
    async def receive():
        return {"type": "http.request", "body": b""}
    p, _, qs = path.partition("?")
    hdrs = [(b"host", b"localhost:8787")] + ([(b"cookie", cookie.encode())] if cookie else [])
    asyncio.run(app.app({"type": "http", "method": "GET", "path": p, "query_string": qs.encode(), "scheme": "http",
                         "server": ("127.0.0.1", 8787), "client": ("127.0.0.1", 5000), "headers": hdrs}, receive, send))
    return out["status"], out["headers"]

st, hd = req("/auth/google?next=/calendar")
loc = dict(hd)["location"]; oauth = [v for k, v in hd if k == "set-cookie" and v.startswith("qw_oauth=")][0].split(";")[0]
assert st == 303 and loc.startswith("https://accounts.google.com/o/oauth2/v2/auth?") and "path=/auth/google" in [v for k, v in hd if k == "set-cookie"][0].lower()
state = dict(_up.parse_qsl(_up.urlparse(loc).query))["state"]
parts = app.unsign(oauth.split("=", 1)[1]).split(".")
seen_code = {}
app.google_token = lambda code, verifier: seen_code.update(code=code, verifier=verifier) or {"id_token": id_token(nonce=parts[2])}
st, hd = req(f"/auth/google/callback?state={state}&code=abc", oauth)
assert st == 303 and dict(hd)["location"] == "/calendar" and any(v.startswith("qw_session=") for k, v in hd if k == "set-cookie"), (st, hd)
assert seen_code == {"code": "abc", "verifier": parts[1]}  # PKCE verifier from our cookie, not the URL
assert req(f"/auth/google/callback?state=tampered&code=abc", oauth)[0] == 401  # state must match
assert req(f"/auth/google/callback?state={state}&code=abc")[0] == 401  # no cookie: started elsewhere
assert req(f"/auth/google/callback?state={state}&code=abc", "qw_oauth=forged.value")[0] == 401
app.google_token = lambda code, verifier: {"id_token": id_token(nonce=parts[2], email="stranger@example.com")}
assert req(f"/auth/google/callback?state={state}&code=abc", oauth)[0] == 401  # verified but not on the list
assert req(f"/auth/google/callback?state={state}&error=access_denied", oauth)[0] == 401
assert req("/")[0] == 303 and "Sign in with Google" in app.page_signin() and "type=password" not in app.page_signin()  # Google only: no password box
app.GOOGLE_ID, app.ALLOWED_EMAILS = "", set()
print("ok google sign-in")
