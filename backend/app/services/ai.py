"""Gemini, using the user's own API key or an optional server-wide fallback key."""
from google import genai
from google.genai import errors, types

from app.core.config import get_settings
from app.core.security import decrypt
from app.models import User


class NoGeminiKey(Exception):
    pass


class AIError(Exception):
    pass


def _resolve_key(user: User) -> str | None:
    if user.gemini_key_enc:
        return decrypt(user.gemini_key_enc)
    fallback = get_settings().default_gemini_api_key.strip()
    return fallback or None


def has_key(user: User) -> bool:
    return _resolve_key(user) is not None


def _client(user: User) -> genai.Client:
    key = _resolve_key(user)
    if not key:
        raise NoGeminiKey("Add your Gemini API key in Settings first")
    return genai.Client(api_key=key)


async def generate(user: User, model: str, system: str, prompt: str) -> str:
    client = _client(user)  # held for the whole call: a client collected mid-request closes its connection pool
    try:
        r = await client.aio.models.generate_content(model=model, contents=prompt,
                                                     config=types.GenerateContentConfig(system_instruction=system))
    except errors.APIError as e:
        raise AIError(f"Gemini: {e.message or e}"[:300]) from None
    text = (r.text or "").strip()
    if not text:
        raise AIError("Gemini returned nothing")
    return text


async def image(user: User, model: str, prompt: str) -> tuple[bytes, str]:
    client = _client(user)
    try:
        r = await client.aio.models.generate_content(
            model=model, contents=prompt,
            config=types.GenerateContentConfig(response_modalities=["IMAGE"], image_config=types.ImageConfig(aspect_ratio="1:1")))
    except errors.APIError as e:
        raise AIError(f"Gemini: {e.message or e}"[:300]) from None
    for part in (r.candidates[0].content.parts if r.candidates and r.candidates[0].content else []):
        if part.inline_data and part.inline_data.data:
            return part.inline_data.data, ".png" if "png" in (part.inline_data.mime_type or "") else ".jpg"
    raise AIError("Gemini returned no image")
