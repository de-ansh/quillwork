"""Extract LinkedIn editorial profile fields from an uploaded resume (PDF, DOCX, TXT, MD) in memory."""
import base64
import binascii
import io
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from app.models import User
from app.services import ai
from app.services.writing import parse_profile_json, resume_prompt

MAX_BYTES = 5 * 1024 * 1024
MAX_DOCX_XML_BYTES = 10 * 1024 * 1024
ALLOWED_EXT = {".pdf", ".docx", ".txt", ".md"}
WORD_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class ResumeError(ValueError):
    """A readable refusal when a resume file cannot be parsed."""


def decode_resume(filename: str, content_base64: str) -> tuple[str, bytes]:
    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_EXT:
        raise ResumeError("Upload a PDF, DOCX, TXT, or MD resume")
    payload = content_base64.strip()
    if payload.startswith("data:") and "," in payload:
        payload = payload.split(",", 1)[1]
    try:
        raw = base64.b64decode(payload, validate=True)
    except (ValueError, binascii.Error):
        raise ResumeError("Invalid resume file encoding") from None
    if not raw:
        raise ResumeError("Resume file is empty")
    if len(raw) > MAX_BYTES:
        raise ResumeError("Resume file must be 5 MB or smaller")
    return ext, raw


def _extract_docx_text(raw: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            if "word/document.xml" not in zf.namelist():
                raise ResumeError("DOCX file is missing document text")
            info = zf.getinfo("word/document.xml")
            if info.file_size > MAX_DOCX_XML_BYTES:
                raise ResumeError("DOCX document is too large")
            xml_bytes = zf.read("word/document.xml")[:MAX_DOCX_XML_BYTES]
    except zipfile.BadZipFile:
        raise ResumeError("Could not read DOCX file") from None

    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        raise ResumeError("Could not parse DOCX contents") from None

    paragraphs = []
    for p in root.iter(f"{WORD_NS}p"):
        line = "".join(t.text or "" for t in p.iter(f"{WORD_NS}t")).strip()
        if line:
            paragraphs.append(line)
    text = "\n".join(paragraphs).strip() or "".join(root.itertext()).strip()
    if len(text) < 20:
        raise ResumeError("Resume file has too little readable text")
    return text


async def extract_profile_from_resume(user: User, model: str, filename: str, content_base64: str) -> dict:
    ext, raw = decode_resume(filename, content_base64)
    if ext == ".pdf":
        if not raw.lstrip().startswith(b"%PDF-"):
            raise ResumeError("File does not look like a valid PDF")
        system, prompt = resume_prompt(None)
        raw_json = await ai.generate(user, model, system, prompt, attachment=(raw, "application/pdf"), json_output=True)
    elif ext == ".docx":
        text = _extract_docx_text(raw)
        system, prompt = resume_prompt(text)
        raw_json = await ai.generate(user, model, system, prompt, json_output=True)
    else:
        text = raw.decode("utf-8", errors="replace").strip()
        if len(text) < 20:
            raise ResumeError("Resume file has too little readable text")
        system, prompt = resume_prompt(text)
        raw_json = await ai.generate(user, model, system, prompt, json_output=True)

    try:
        return parse_profile_json(raw_json)
    except (ValueError, TypeError) as e:
        raise ResumeError(str(e)) from None
