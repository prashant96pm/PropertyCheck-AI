"""Gemini access through Vertex AI (preferred) or the Gemini API (local dev).

Vertex AI: set GOOGLE_CLOUD_PROJECT (+ GEMINI_LOCATION, default "global") and provide Application
Default Credentials (the service account on Cloud Run or a Compute Engine VM). Gemini API: set GEMINI_API_KEY.
If neither is configured, `enabled()` is False and callers use deterministic fallbacks.
Check a setup with: python -m app.ai.check
"""
from __future__ import annotations

import logging
import time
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
THINKING_LEVELS = {"minimal", "low", "medium", "high"}


def enabled() -> bool:
    s = get_settings()
    return bool(genai and s.ai_enabled and (s.google_cloud_project or s.gemini_api_key))


def backend_name() -> str:
    s = get_settings()
    if not enabled():
        return "disabled"
    return "vertex-ai" if s.google_cloud_project else "gemini-api"


_calls = {"day": "", "n": 0}


def _within_daily_limit() -> bool:
    """AI_DAILY_CALL_LIMIT caps Gemini calls per day (counted per server process), so a public demo
    link can't run up a large bill. Over the limit, callers get None and use their non-AI fallback."""
    limit = get_settings().ai_daily_call_limit
    if limit <= 0:
        return True
    today = time.strftime("%Y-%m-%d")
    if _calls["day"] != today:
        _calls.update(day=today, n=0)
    if _calls["n"] >= limit:
        log.warning("AI_DAILY_CALL_LIMIT (%s) reached; using fallbacks until tomorrow", limit)
        return False
    _calls["n"] += 1
    return True


def client():
    global _client
    if _client is None:
        s = get_settings()
        http = types.HttpOptions(timeout=s.gemini_timeout_seconds * 1000)
        if s.google_cloud_project:
            _client = genai.Client(vertexai=True, project=s.google_cloud_project,
                                   location=s.gemini_location or s.google_cloud_location, http_options=http)
        else:
            _client = genai.Client(api_key=s.gemini_api_key, http_options=http)
    return _client


def _config(system: str | None, json_mode: bool = False, **extra):
    s = get_settings()
    level = (s.gemini_thinking_level or "").lower()
    thinking = types.ThinkingConfig(thinking_level=level.upper()) if level in THINKING_LEVELS else None
    return types.GenerateContentConfig(system_instruction=system, thinking_config=thinking,
                                       response_mime_type="application/json" if json_mode else None, **extra)


def generate(prompt: str, system: str | None = None, json_mode: bool = False) -> str | None:
    if not enabled() or not _within_daily_limit():
        return None
    try:
        r = client().models.generate_content(model=get_settings().gemini_model, contents=prompt, config=_config(system, json_mode))
        return (r.text or "").strip() or None
    except Exception as e:  # network / quota / auth errors must not break the product
        log.warning("Gemini generate failed: %s", e)
        return None


def generate_with_parts(parts: list, system: str | None = None, json_mode: bool = False) -> str | None:
    """Multimodal call (e.g. an image of a deed + instructions)."""
    if not enabled() or not _within_daily_limit():
        return None
    try:
        r = client().models.generate_content(model=get_settings().gemini_model, contents=parts, config=_config(system, json_mode))
        return (r.text or "").strip() or None
    except Exception as e:
        log.warning("Gemini multimodal call failed: %s", e)
        return None


def image_part(data: bytes, mime: str):
    return types.Part.from_bytes(data=data, mime_type=mime)


def chat_with_tools(system: str, history: list[tuple[str, str]], message: str, tools: list[Callable]) -> str | None:
    """Multi-turn chat with automatic function calling. history = [(role, text)] with role user|assistant.
    The SDK runs the tool calls and returns the model's final answer (thought signatures are handled by the SDK)."""
    if not enabled() or not _within_daily_limit():
        return None
    try:
        contents = [types.Content(role="user" if r == "user" else "model", parts=[types.Part(text=t)]) for r, t in history]
        contents.append(types.Content(role="user", parts=[types.Part(text=message)]))
        cfg = _config(system, tools=tools, automatic_function_calling=types.AutomaticFunctionCallingConfig(maximum_remote_calls=8))
        r = client().models.generate_content(model=get_settings().gemini_model, contents=contents, config=cfg)
        return (r.text or "").strip() or None
    except Exception as e:
        log.warning("Gemini chat failed: %s", e)
        return None


def check() -> dict:
    """Live check of the configured Gemini setup: a plain reply and one tool call. Never raises."""
    s = get_settings()
    out = {"backend": backend_name(), "model": s.gemini_model, "ok": False,
           "location": (s.gemini_location or s.google_cloud_location) if s.google_cloud_project else None}
    if not genai:
        return {**out, "error": "The google-genai package is not installed."}
    if not s.ai_enabled:
        return {**out, "error": "AI_ENABLED is false."}
    if not enabled():
        return {**out, "error": "Set GOOGLE_CLOUD_PROJECT (Vertex AI) or GEMINI_API_KEY."}
    try:
        t0 = time.monotonic()
        r = client().models.generate_content(model=s.gemini_model, contents="Reply with the single word OK.", config=_config(None))
        out["reply_ms"] = round((time.monotonic() - t0) * 1000)
        out["reply"] = (r.text or "").strip()[:40]

        calls = []

        def lookup_survey(survey_no: str) -> dict:
            """Look up a land parcel by survey number.

            Args:
                survey_no: Survey number, e.g. "42/1".
            """
            calls.append(survey_no)
            return {"survey_no": survey_no, "owner": "Test Owner", "note": "test data"}

        t0 = time.monotonic()
        r = client().models.generate_content(
            model=s.gemini_model, contents="Who owns survey number 42/1? Use the tool.",
            config=_config(None, tools=[lookup_survey], automatic_function_calling=types.AutomaticFunctionCallingConfig(maximum_remote_calls=3)))
        out["tool_ms"] = round((time.monotonic() - t0) * 1000)
        out["tool_called"] = bool(calls)
        out["tool_reply"] = (r.text or "").strip()[:120]
        out["ok"] = bool(out["reply"]) and out["tool_called"]
        if not out["tool_called"]:
            out["error"] = "The model answered but did not call the tool."
    except Exception as e:
        out["error"] = f"{type(e).__name__}: {e}"[:500]
    return out
