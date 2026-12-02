"""Turns service refusals into HTTP answers the React app can show as-is."""
from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app.services.ai import AIError, NoGeminiKey
from app.services.posts import ActionError


def install(app: FastAPI) -> None:
    for exc, status in ((ActionError, 400), (NoGeminiKey, 409), (AIError, 502)):
        app.add_exception_handler(exc, lambda request, e, status=status: JSONResponse({"detail": str(e)}, status_code=status))
