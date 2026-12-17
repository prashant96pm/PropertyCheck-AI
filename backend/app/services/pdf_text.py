"""Fonts and text runs for PDF reports in Indian languages.

ReportLab shapes complex scripts (conjuncts, vowel signs) with HarfBuzz when `uharfbuzz` is installed,
but each Noto font covers one script only, so mixed text is split into runs: Indian-script runs get
that script's Noto font and everything else (Latin, digits, record numbers) gets Noto Sans.
If the fonts are missing, reports fall back to English in Helvetica.
"""
from __future__ import annotations

import logging
import re
from functools import lru_cache
from xml.sax.saxutils import escape

from reportlab.lib.fonts import addMapping
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from app.core.config import get_settings

log = logging.getLogger(__name__)

# Unicode block -> Noto font family suffix
SCRIPTS = [
    (0x0900, 0x097F, "Devanagari"), (0x0980, 0x09FF, "Bengali"), (0x0A00, 0x0A7F, "Gurmukhi"), (0x0A80, 0x0AFF, "Gujarati"),
    (0x0B00, 0x0B7F, "Oriya"), (0x0B80, 0x0BFF, "Tamil"), (0x0C00, 0x0C7F, "Telugu"), (0x0C80, 0x0CFF, "Kannada"),
    (0x0D00, 0x0D7F, "Malayalam"), (0xA8E0, 0xA8FF, "Devanagari"),
]
# Characters every Indic Noto font also has: they stay in the surrounding run so words aren't cut apart.
NEUTRAL = set(" \t\n,.():;/%'\"?!0123456789\u0964\u0965\u200c\u200d\u20b9\u00a0")
DANDA = {"\u0964", "\u0965"}


def _script(ch: str) -> str | None:
    o = ord(ch)
    for lo, hi, name in SCRIPTS:
        if lo <= o <= hi:
            return name
    return None


@lru_cache
def fonts_ready() -> bool:
    """Register Noto Sans and the Indian-script Noto fonts once. False if they aren't installed."""
    d = get_settings().report_font_dir
    try:
        for fam in ["", *sorted({s for *_, s in SCRIPTS})]:
            name = f"NotoSans{fam}"
            pdfmetrics.registerFont(TTFont(name, str(d / f"{name}-Regular.ttf")))
            bold = d / f"{name}-Bold.ttf"
            pdfmetrics.registerFont(TTFont(f"{name}-Bold", str(bold if bold.exists() else d / f"{name}-Regular.ttf")))
            for b, i in ((0, 0), (0, 1)):
                addMapping(name, b, i, name)
            for b, i in ((1, 0), (1, 1)):
                addMapping(name, b, i, f"{name}-Bold")
        return True
    except Exception as e:  # missing font files: English report in Helvetica
        log.warning("PDF fonts unavailable in %s (%s); reports will be English only", d, e)
        return False


def base_fonts() -> tuple[str, str]:
    return ("NotoSans", "NotoSans-Bold") if fonts_ready() else ("Helvetica", "Helvetica-Bold")


def _neutral(ch: str, script: str | None) -> bool:
    return ch in NEUTRAL or (ch == "-" and script != "Oriya")


def _font(text: str, script: str | None) -> str:
    return f'<font name="NotoSans{script}">{escape(text)}</font>' if script else escape(text)


def _word(w: str) -> str:
    """One space-free word in one font. ReportLab shapes a whole word with the font of its first
    character, so a word must not mix fonts: punctuation and digits next to Indian-script letters
    use the Indian font (which has them). A word that really mixes Latin letters and an Indian script
    is split with a zero-width space, which ReportLab draws as a normal word gap."""
    scripts = {_script(c) for c in w if c not in DANDA} - {None}
    if not scripts:
        return _font(w, "Devanagari") if any(c in DANDA for c in w) and all(_neutral(c, None) for c in w) else escape(w)
    if len(scripts) == 1:
        sc = next(iter(scripts))
        if all(_script(c) == sc or _neutral(c, sc) for c in w):
            return _font(w, sc)
    runs: list[tuple[str | None, str]] = []
    for ch in w:
        sc = _script(ch)
        if ch in DANDA or (sc is None and runs and _neutral(ch, runs[-1][0])):
            sc = runs[-1][0] if runs else sc
        if runs and runs[-1][0] == sc:
            runs[-1] = (sc, runs[-1][1] + ch)
        else:
            runs.append((sc, ch))
    return "\u200b".join(_font(t, sc) for sc, t in runs)


def fx(value) -> str:
    """Escape text for a Paragraph and put each Indian-script word in its script's font."""
    if value is None:
        return ""
    s = str(value)
    if not fonts_ready() or not any(_script(c) for c in s):
        return escape(s)
    return "".join(escape(tok) if not tok or tok.isspace() else _word(tok) for tok in re.split(r"(\s+)", s))
