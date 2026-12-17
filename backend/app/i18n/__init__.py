"""Server-side translations for watchlist alerts and PDF reports.

The JSON files here are generated from the web app's locales (web/src/lib/locales) by
`npm run export:i18n` in web/, and `npm run check:i18n` fails when they are out of date, so the
web app and the server always say the same thing. en.json holds the English templates.
Deed, survey and reference numbers are never translated; names, places and record terms are shown
in the reader's script through the "n:" glossary (see loc()), the same one the web app uses.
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

    def loc(self, value) -> str:
        return loc(value, self.lang)

    def own(self, key: str, params: dict | None, fallback: str) -> str:
        """Only this language's own template; English and untranslated keys keep the server's text."""
        return fill(self.d[key], params) if self.lang != "en" and key in self.d else fallback


_TOKEN = re.compile(r"[A-Za-z][A-Za-z.&'’-]*|\s+|[^A-Za-z\s]")
_MAX_SPAN = 15


def loc(value, lang: str | None) -> str:
    """A record value (name, place, office, deed type, land use) in `lang`, through the "n:" glossary.

    The longest known phrase wins; words the glossary doesn't know stay as recorded. Mirrors loc() in
    web/src/lib/locale-state.ts.
    """
    if value is None:
        return ""
    s = str(value)
    lang = normalize(lang)
    if lang == "en" or not s or not re.search(r"[A-Za-z]", s):
        return s
    d = strings(lang)
    if ("n:" + s) in d:
        return d["n:" + s]
    tokens = _TOKEN.findall(s) or [s]
    out, i = [], 0
    while i < len(tokens):
        tok = tokens[i]
        if not tok[0].isascii() or not tok[0].isalpha():
            out.append(tok)
            i += 1
            continue
        hit, end, span = None, i, ""
        for j in range(i, min(len(tokens), i + _MAX_SPAN)):
            span += tokens[j]
            if ("n:" + span) in d:
                hit, end = d["n:" + span], j
        if hit:
            out.append(hit)
            i = end + 1
        else:
            bare = d.get("n:" + tok[:-1]) if tok.endswith(".") else None
            out.append(bare + "." if bare else tok)
            i += 1
    return "".join(out)


@lru_cache(maxsize=256)
def _template_re(key: str):
    tpl = strings("en").get(key)
    if not tpl:
        return None, ()
    names = tuple(re.findall(r"\{(\w+)\}", tpl))
    # re.split with a group keeps the placeholders at the odd positions
    pattern = "".join("(.+?)" if i % 2 else re.escape(part) for i, part in enumerate(re.split(r"(\{\w+\})", tpl)))
    return re.compile("^" + pattern + "$", re.S), names


def infer_params(key: str, english: str) -> dict | None:
    """Params for a detail written before params were stored, read back from its English text."""
    rx, names = _template_re(key)
    m = rx.match(english or "") if rx else None
    if not m:
        return None
    out = {}
    for name, v in zip(names, m.groups()):
        out[name] = int(v) if v.isdigit() else v
    return out


@lru_cache(maxsize=16)
def _reverse(lang: str) -> tuple[tuple[str, str], ...]:
    pairs = {v: k[2:] for k, v in strings(lang).items() if k.startswith("n:") and v and v != k[2:]}
    return tuple(sorted(pairs.items(), key=lambda kv: -len(kv[0])))


def delocalize(text: str, lang: str | None) -> str:
    """Glossary terms typed in `lang` (e.g. "हेब्बाल") turned back into the records' English spelling,
    so lookups that match English names also work for text typed in an Indian script."""
    lang = normalize(lang)
    if lang == "en" or not text:
        return text
    for local, english in _reverse(lang):
        if local in text:
            text = text.replace(local, english)
    return text
