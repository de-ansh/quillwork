"""Gemini, always with the user's own API key."""
from google import genai
from google.genai import errors, types

from app.core.security import decrypt
from app.models import User


class NoGeminiKey(Exception):
    pass


class AIError(Exception):
    pass


def _client(user: User) -> genai.Client:
    if not user.gemini_key_enc:
        raise NoGeminiKey("Add your Gemini API key in Settings first")
    return genai.Client(api_key=decrypt(user.gemini_key_enc))


async def generate(
    user: User,
    model: str,
    system: str,
    prompt: str,
    *,
    attachment: tuple[bytes, str] | None = None,
    json_output: bool = False,
) -> str:
    client = _client(user)  # held for the whole call: a client collected mid-request closes its connection pool
    contents: str | list = prompt
    if attachment is not None:
        raw, mime = attachment
        contents = [prompt, types.Part.from_bytes(data=raw, mime_type=mime)]
    cfg = types.GenerateContentConfig(
        system_instruction=system,
        **({"response_mime_type": "application/json"} if json_output else {}),
    )
    try:
        r = await client.aio.models.generate_content(model=model, contents=contents, config=cfg)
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
