"""Tests for extracting editorial profile fields from uploaded resumes (PDF, DOCX, TXT, MD)."""
import base64
import io
import json
import zipfile

import pytest

from app.core.security import encrypt
from app.models import Profile, User
from app.services import ai, resume
from app.services.writing import parse_profile_json
from app.tests.conftest import ORIGIN, signed_in


def _make_docx(paragraphs: list[str]) -> bytes:
    buf = io.BytesIO()
    body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs)
    xml = f'<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>{body}</w:body></w:document>'
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("word/document.xml", xml)
    return buf.getvalue()


@pytest.fixture
def fake_resume_ai(monkeypatch):
    seen = []

    async def generate(user, model, system, prompt, *, attachment=None, json_output=False):
        seen.append({"user_id": user.id, "prompt": prompt, "attachment": attachment, "json_output": json_output})
        return json.dumps({
            "about": "Staff backend engineer with 9 years building distributed Postgres systems.",
            "voice": "Direct, technical, plain-spoken.",
            "audience": "Backend engineers and engineering leads",
            "formatting": "Hook line, 3 short paragraphs, question at end",
            "hashtags": "2-3 specific tags",
            "avoid": "Hype and buzzwords",
            "topics": ["Postgres scaling", "API idempotency", "Postgres scaling", "On-call reliability"],
        })

    monkeypatch.setattr(ai, "generate", generate)
    return seen


def test_parse_profile_json_strips_fences_and_dedupes():
    raw = '```json\n{"about": "Built billing APIs.", "topics": ["Payments", "Payments", "  ", "APIs"]}\n```'
    out = parse_profile_json(raw)
    assert out["about"] == "Built billing APIs."
    assert out["topics"] == ["Payments", "APIs"]

    with pytest.raises(ValueError, match="Could not parse"):
        parse_profile_json("not json")
    with pytest.raises(ValueError, match="enough readable details"):
        parse_profile_json("{}")


def test_decode_resume_validation():
    with pytest.raises(resume.ResumeError, match="PDF, DOCX, TXT, or MD"):
        resume.decode_resume("malware.exe", base64.b64encode(b"MZ").decode())
    with pytest.raises(resume.ResumeError, match="Invalid"):
        resume.decode_resume("cv.txt", "%%%not-base64%%%")
    with pytest.raises(resume.ResumeError, match="empty"):
        resume.decode_resume("cv.txt", "")
    with pytest.raises(resume.ResumeError, match="5 MB"):
        resume.decode_resume("cv.txt", base64.b64encode(b"a" * (resume.MAX_BYTES + 1)).decode())

    ext, raw = resume.decode_resume("cv.md", "data:text/markdown;base64," + base64.b64encode(b"# Engineer").decode())
    assert ext == ".md" and raw == b"# Engineer"


async def test_from_resume_supports_txt_docx_and_pdf_without_mutating_profile(client, db, fake_resume_ai):
    user = User(name="Ann", gemini_key_enc=encrypt("AIza-test-key-123456"), profile=Profile(about="Old bio", topics=["Old"]))
    db.add(user)
    await db.commit()
    signed_in(client, user)

    # 1. TXT upload
    txt_b64 = base64.b64encode(b"Ann Doe - Staff Backend Engineer working on Postgres and Kafka.").decode()
    r = await client.post("/api/v1/profile/from-resume", json={"filename": "resume.txt", "content_base64": txt_b64}, headers=ORIGIN)
    assert r.status_code == 200
    body = r.json()
    assert body["about"].startswith("Staff backend engineer")
    assert body["topics"] == ["Postgres scaling", "API idempotency", "On-call reliability"]
    assert fake_resume_ai[-1]["json_output"] is True and fake_resume_ai[-1]["attachment"] is None
    assert "Postgres and Kafka" in fake_resume_ai[-1]["prompt"]

    # 2. DOCX upload
    docx_bytes = _make_docx(["Ann Doe", "Built distributed payment queues in Python and Go."])
    r_docx = await client.post(
        "/api/v1/profile/from-resume",
        json={"filename": "resume.docx", "content_base64": base64.b64encode(docx_bytes).decode()},
        headers=ORIGIN,
    )
    assert r_docx.status_code == 200
    assert "distributed payment queues" in fake_resume_ai[-1]["prompt"]

    # 3. PDF upload
    pdf_bytes = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF"
    r_pdf = await client.post(
        "/api/v1/profile/from-resume",
        json={"filename": "cv.pdf", "content_base64": base64.b64encode(pdf_bytes).decode()},
        headers=ORIGIN,
    )
    assert r_pdf.status_code == 200
    assert fake_resume_ai[-1]["attachment"] == (pdf_bytes, "application/pdf")

    # Profile in DB is unchanged until user explicitly saves
    prof = await db.get(Profile, user.id)
    assert prof.about == "Old bio" and prof.topics == ["Old"]


async def test_from_resume_rejects_bad_files_csrf_and_missing_gemini_key(client, make_user):
    no_key = await make_user(name="NoKey")
    signed_in(client, no_key)

    valid_txt = base64.b64encode(b"Senior engineer with 10 years experience in Python.").decode()
    assert (await client.post("/api/v1/profile/from-resume", json={"filename": "cv.txt", "content_base64": valid_txt})).status_code == 403
    assert (await client.post("/api/v1/profile/from-resume", json={"filename": "cv.txt", "content_base64": valid_txt}, headers=ORIGIN)).status_code == 409

    # Bad PDF header & corrupt DOCX fail before/without AI
    has_key = await make_user(name="HasKey", gemini_key_enc=encrypt("AIza-test-key-123456"))
    client.cookies.clear()
    signed_in(client, has_key)

    bad_pdf = await client.post(
        "/api/v1/profile/from-resume",
        json={"filename": "fake.pdf", "content_base64": base64.b64encode(b"not a pdf").decode()},
        headers=ORIGIN,
    )
    assert bad_pdf.status_code == 400 and "valid PDF" in bad_pdf.json()["detail"]

    bad_docx = await client.post(
        "/api/v1/profile/from-resume",
        json={"filename": "bad.docx", "content_base64": base64.b64encode(b"not a zip").decode()},
        headers=ORIGIN,
    )
    assert bad_docx.status_code == 400 and "DOCX" in bad_docx.json()["detail"]
