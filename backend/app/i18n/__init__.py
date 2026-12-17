"""Server-side translations for watchlist alerts and PDF reports.

The JSON files here are generated from the web app's locales (web/src/lib/locales) by
`npm run export:i18n` in web/, and `npm run check:i18n` fails when they are out of date, so the
web app and the server always say the same thing. en.json holds the English templates.
Record data (names, deed and survey numbers) is never translated.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

DIR = Path(__file__).parent
LANGS = ("en", "hi", "bn", "mr", "te", "ta", "gu", "kn", "ml", "or", "pa", "as", "kok")


def normalize(lang: str | None) -> str:
    lang = (lang or "").strip().lower()
    return lang if lang in LANGS else "en"


@lru_cache
def strings(lang: str) -> dict[str, str]:
    p = DIR / f"{normalize(lang)}.json"
    return json.loads(p.read_text("utf-8")) if p.exists() else {}


def group_in(n: int | float) -> str:
    """1234567 -> 12,34,567 (Indian digit grouping, as the web app shows numbers)."""
    whole = str(abs(int(n)))
    head, tail = whole[:-3], whole[-3:]
    if head:
        head = re.sub(r"(\d)(?=(\d{2})+$)", r"\1,", head)
    return ("-" if n < 0 else "") + (f"{head},{tail}" if head else tail)


def _show(v) -> str:
    if v is None or v == "":
        return "-"
    if isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v) >= 1000:
        return group_in(v)
    return str(v)


def fill(template: str, params: dict | None) -> str:
    return re.sub(r"\{(\w+)\}", lambda m: _show((params or {}).get(m.group(1))), template) if params else template


class Translator:
    """t(key, params, fallback): the language's template, else the English template, else `fallback`."""

    def __init__(self, lang: str | None):
        self.lang = normalize(lang)
        self.d = strings(self.lang)
        self.en = strings("en")

    def has(self, key: str) -> bool:
        return key in self.d

    def __call__(self, key: str, params: dict | None = None, fallback: str | None = None) -> str:
        tpl = self.d.get(key) or self.en.get(key)
        if tpl is None:
            return fallback if fallback is not None else key
        return fill(tpl, params)

    def own(self, key: str, params: dict | None, fallback: str) -> str:
        """Only this language's own template; English and untranslated keys keep the server's text."""
        return fill(self.d[key], params) if self.lang != "en" and key in self.d else fallback
