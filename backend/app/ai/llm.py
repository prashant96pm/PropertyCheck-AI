"""Gemini access through Vertex AI (preferred) or the Gemini API (local dev).

Vertex AI: set GOOGLE_CLOUD_PROJECT (+ GOOGLE_CLOUD_LOCATION) and provide Application
Default Credentials (service account on Cloud Run). Gemini API: set GEMINI_API_KEY.
If neither is configured, `enabled()` is False and callers use deterministic fallbacks.
"""
from __future__ import annotations

import logging
from typing import Callable

from app.core.config import get_settings

log = logging.getLogger("propertycheck.ai")

try:
    from google import genai
    from google.genai import types
except ImportError:  # pragma: no cover
    genai = None
    types = None

_client = None


def enabled() -> bool:
    s = get_settings()
    return bool(genai and s.ai_enabled and (s.google_cloud_project or s.gemini_api_key))


def backend_name() -> str:
    s = get_settings()
    if not enabled():
        return "disabled"
    return "vertex-ai" if s.google_cloud_project else "gemini-api"


def client():
    global _client
    if _client is None:
        s = get_settings()
        if s.google_cloud_project:
            _client = genai.Client(vertexai=True, project=s.google_cloud_project, location=s.google_cloud_location)
        else:
            _client = genai.Client(api_key=s.gemini_api_key)
    return _client


def generate(prompt: str, system: str | None = None, json_mode: bool = False) -> str | None:
    if not enabled():
        return None
    try:
        cfg = types.GenerateContentConfig(system_instruction=system, temperature=0.2,
                                          response_mime_type="application/json" if json_mode else None)
        r = client().models.generate_content(model=get_settings().gemini_model, contents=prompt, config=cfg)
        return (r.text or "").strip() or None
    except Exception as e:  # network / quota / auth errors must not break the product
        log.warning("Gemini generate failed: %s", e)
        return None


def generate_with_parts(parts: list, system: str | None = None, json_mode: bool = False) -> str | None:
    """Multimodal call (e.g. an image of a deed + instructions)."""
    if not enabled():
        return None
    try:
        cfg = types.GenerateContentConfig(system_instruction=system, temperature=0.1,
                                          response_mime_type="application/json" if json_mode else None)
        r = client().models.generate_content(model=get_settings().gemini_model, contents=parts, config=cfg)
        return (r.text or "").strip() or None
    except Exception as e:
        log.warning("Gemini multimodal call failed: %s", e)
        return None


def image_part(data: bytes, mime: str):
    return types.Part.from_bytes(data=data, mime_type=mime)


def chat_with_tools(system: str, history: list[tuple[str, str]], message: str, tools: list[Callable]) -> str | None:
    """Multi-turn chat with automatic function calling. history = [(role, text)] with role user|assistant."""
    if not enabled():
        return None
    try:
        contents = [types.Content(role="user" if r == "user" else "model", parts=[types.Part(text=t)]) for r, t in history]
        contents.append(types.Content(role="user", parts=[types.Part(text=message)]))
        cfg = types.GenerateContentConfig(
            system_instruction=system, temperature=0.2, tools=tools,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(maximum_remote_calls=8),
        )
        r = client().models.generate_content(model=get_settings().gemini_model, contents=contents, config=cfg)
        return (r.text or "").strip() or None
    except Exception as e:
        log.warning("Gemini chat failed: %s", e)
        return None
