#!/usr/bin/env python3
"""Translation review kit: export the UI strings to Excel for native-speaker review, then import the fixes.

  python web/scripts/translation_review.py export [--out DIR] [--lang hi,ta]
      Writes one workbook per language (propertycheck-translations-<lang>.xlsx) and one workbook
      with every language (propertycheck-translations-all.xlsx).

  python web/scripts/translation_review.py import FILE.xlsx [FILE.xlsx ...] [--dry-run]
      Reads the "Corrected translation" column from each language sheet, checks it, and writes
      the accepted fixes into web/src/lib/locales/<lang>.ts. It then refreshes the backend copies
      (npm run export:i18n) and runs npm run check:i18n.

Needs: pip install openpyxl
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

try:
    from openpyxl import Workbook, load_workbook
    from openpyxl.formatting.rule import FormulaRule
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation
except ImportError:  # pragma: no cover
    sys.exit("This script needs openpyxl: pip install openpyxl")

WEB = Path(__file__).resolve().parent.parent
LOCALES = WEB / "src" / "lib" / "locales"

LANGS = {
    "hi": "Hindi", "bn": "Bengali", "mr": "Marathi", "te": "Telugu", "ta": "Tamil", "gu": "Gujarati",
    "kn": "Kannada", "ml": "Malayalam", "or": "Odia", "pa": "Punjabi", "as": "Assamese", "kok": "Konkani",
}
STATUSES = ["OK", "Needs fix", "Unsure"]
PLACEHOLDER = re.compile(r"\{[a-zA-Z_][a-zA-Z0-9_]*\}")

# Column layout of a language sheet.
HEADERS = ["#", "Where it appears", "English", "Current translation", "Status", "Corrected translation",
           "Reviewer note", "Must keep", "Auto check", "Key (do not edit)"]
COL = {h: i + 1 for i, h in enumerate(HEADERS)}
WIDTHS = [6, 22, 48, 48, 12, 48, 30, 18, 22, 30]

AREAS = [
    ("n:", "Names and place terms"),
    ("pdf.", "PDF report"),
    ("bot.", "Ask BhuVani answers"),
    ("alert.", "Watchlist alerts"),
    ("detail.", "Risk explanations"),
    ("factor.", "Risk explanations"),
    ("summary.", "Risk explanations"),
    ("severity.", "Risk explanations"),
    ("grade.", "Risk explanations"),
    ("kind.", "Risk explanations"),
    ("verify.", "Risk explanations"),
]

FONT = "Arial"
INDIC_FONT = "Nirmala UI"  # Ships with Windows and covers every Indic script; Excel falls back elsewhere.
HEAD_FILL = PatternFill("solid", fgColor="1F3A5F")
INPUT_FILL = PatternFill("solid", fgColor="FFF5CC")
LOCKED_FILL = PatternFill("solid", fgColor="F2F2F2")
WARN_FILL = PatternFill("solid", fgColor="FDE2E1")


def read_locale(name: str) -> tuple[str, dict[str, str], str]:
    """Return (text before the JSON, strings, text after) for a locale file."""
    src = (LOCALES / f"{name}.ts").read_text(encoding="utf8")
    start = src.index("= ") + 2
    end = src.rindex(";\nexport default")
    return src[:start], json.loads(src[start:end]), src[end:]


def write_locale(name: str, head: str, strings: dict[str, str], tail: str) -> None:
    (LOCALES / f"{name}.ts").write_text(head + json.dumps(strings, indent=2, ensure_ascii=False) + tail, encoding="utf8")


def english_for(key: str, templates: dict[str, str]) -> str:
    if key in templates:
        return templates[key]
    if key.startswith("n:"):
        return key[2:]
    return key


def area_for(key: str) -> str:
    for prefix, area in AREAS:
        if key.startswith(prefix):
            return area
    return "App screens"


def placeholders(text: str) -> list[str]:
    return sorted(set(PLACEHOLDER.findall(text or "")))


def auto_check(english: str, current: str) -> str:
    if placeholders(english) != placeholders(current):
        return "Placeholders differ"
    if current.strip() == english.strip() and re.search(r"[A-Za-z]{3,}", PLACEHOLDER.sub("", english)):
        return "Same as English"
    return ""


def style_header(ws, row: int, ncols: int) -> None:
    for c in range(1, ncols + 1):
        cell = ws.cell(row=row, column=c)
        cell.font = Font(name=FONT, bold=True, color="FFFFFF")
        cell.fill = HEAD_FILL
        cell.alignment = Alignment(vertical="center", wrap_text=True)


def add_language_sheet(wb: Workbook, lang: str, templates: dict[str, str]) -> None:
    _, strings, _ = read_locale(lang)
    ws = wb.create_sheet(f"{LANGS[lang]} ({lang})")
    ws.append(HEADERS)
    style_header(ws, 1, len(HEADERS))
    ws.row_dimensions[1].height = 30
    for i, w in enumerate(WIDTHS, start=1):
        ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = w

    for n, (key, current) in enumerate(strings.items(), start=1):
        english = english_for(key, templates)
        ws.append([n, area_for(key), english, current, None, None, None,
                   " ".join(placeholders(english)), auto_check(english, current), key])
        r = n + 1
        for c in range(1, len(HEADERS) + 1):
            cell = ws.cell(row=r, column=c)
            indic = c in (COL["Current translation"], COL["Corrected translation"])
            cell.font = Font(name=INDIC_FONT if indic else FONT, size=11 if indic else 10,
                             color="7F7F7F" if c in (COL["#"], COL["Key (do not edit)"]) else "000000")
            cell.alignment = Alignment(vertical="top", wrap_text=c in (3, 4, 6, 7, 10))
        for c in (COL["Status"], COL["Corrected translation"], COL["Reviewer note"]):
            ws.cell(row=r, column=c).fill = INPUT_FILL
        ws.cell(row=r, column=COL["Key (do not edit)"]).fill = LOCKED_FILL

    last = len(strings) + 1
    dv = DataValidation(type="list", formula1='"' + ",".join(STATUSES) + '"', allow_blank=True,
                        showErrorMessage=True, errorTitle="Status", error="Choose OK, Needs fix or Unsure.")
    ws.add_data_validation(dv)
    dv.add(f"E2:E{last}")
    ws.conditional_formatting.add(f"I2:I{last}", FormulaRule(formula=['LEN($I2)>0'], fill=WARN_FILL))
    ws.freeze_panes = "D2"
    ws.auto_filter.ref = f"A1:{ws.cell(row=1, column=len(HEADERS)).column_letter}{last}"


def add_guide_sheet(wb: Workbook, langs: list[str]) -> None:
    ws = wb.active
    ws.title = "How to review"
    ws.column_dimensions["A"].width = 26
    for col in "BCDEFG":
        ws.column_dimensions[col].width = 14
    rows = [
        ("PropertyCheck AI translation review", None),
        (f"Exported {date.today().isoformat()} from the app's current strings.", None),
        (None, None),
        ("What to do", None),
        ("1.", "Open your language's sheet. Read the English and the Current translation side by side."),
        ("2.", "Set Status to OK, Needs fix or Unsure for each row you review (yellow cells)."),
        ("3.", "For Needs fix, type the full correct text in Corrected translation. Leave it empty otherwise."),
        ("4.", "Keep every {placeholder} listed under Must keep exactly as written, e.g. {date}, {operator}."),
        ("5.", "Use Reviewer note for questions. Don't edit the grey Key column or add or delete rows."),
        ("6.", "Send the file back. Only the Corrected translation column is imported into the app."),
        (None, None),
        ("Tips", None),
        ("Auto check", "Pink rows are worth a look first: 'Same as English' may be untranslated; 'Placeholders differ' will break text."),
        ("Where it appears", "Filter this column to review one area at a time, e.g. Risk explanations or PDF report."),
        ("Names and place terms", "Land-record terms such as Sy. No., Taluk and Khata. Use the term people use locally."),
        ("Brand names", "Keep PropertyCheck AI and BhuVani as they are, in Latin script or transliterated as you prefer."),
        (None, None),
        ("Example of a fix", None),
        ("English", "Last updated: {date}"),
        ("Current translation", "अंतिम अपडेट: {date}"),
        ("Status", "Needs fix"),
        ("Corrected translation", "अंतिम बार अपडेट किया गया: {date}"),
        ("Reviewer note", "More natural phrasing for a legal page."),
        (None, None),
        ("Progress", None),
    ]
    for a, b in rows:
        ws.append([a, b])
    for r in (1, 4, 12, 18, 25):
        ws.cell(row=r, column=1).font = Font(name=FONT, bold=True, size=14 if r == 1 else 11)
    for row in ws.iter_rows(min_row=2, max_row=24):
        for cell in row:
            if cell.row not in (4, 12, 18):
                cell.font = Font(name=INDIC_FONT if cell.row in (20, 22) and cell.column == 2 else FONT, size=10,
                                 bold=cell.column == 1 and cell.row > 12)
    ws["B21"].fill = INPUT_FILL
    ws["B22"].fill = INPUT_FILL
    ws["B23"].fill = INPUT_FILL

    head = ["Language", "Strings", "OK", "Needs fix", "Unsure", "Not reviewed", "Corrections"]
    ws.append(head)
    hr = ws.max_row
    style_header(ws, hr, len(head))
    for lang in langs:
        sheet = f"'{LANGS[lang]} ({lang})'"
        r = ws.max_row + 1
        ws.append([
            f"{LANGS[lang]} ({lang})",
            f"=COUNTA({sheet}!J:J)-1",
            f'=COUNTIF({sheet}!E:E,"OK")',
            f'=COUNTIF({sheet}!E:E,"Needs fix")',
            f'=COUNTIF({sheet}!E:E,"Unsure")',
            f"=B{r}-C{r}-D{r}-E{r}",
            f"=COUNTA({sheet}!F:F)-1",
        ])
        for c in range(1, len(head) + 1):
            ws.cell(row=r, column=c).font = Font(name=FONT, size=10)
            ws.cell(row=r, column=c).number_format = "#,##0" if c > 1 else "General"
    for row in ws.iter_rows(min_row=1, max_row=hr - 1, min_col=2, max_col=2):
        for cell in row:
            cell.alignment = Alignment(wrap_text=False)


def export(out: Path, langs: list[str]) -> list[Path]:
    _, templates, _ = read_locale("en-templates")
    out.mkdir(parents=True, exist_ok=True)
    written = []
    groups = [[lang] for lang in langs] + ([langs] if len(langs) > 1 else [])
    for group in groups:
        wb = Workbook()
        add_guide_sheet(wb, group)
        for lang in group:
            add_language_sheet(wb, lang, templates)
        name = "all" if len(group) > 1 else group[0]
        path = out / f"propertycheck-translations-{name}.xlsx"
        wb.save(path)
        written.append(path)
    return written


SHEET_RE = re.compile(r"\((\w+)\)\s*$")


def import_files(files: list[Path], dry_run: bool) -> int:
    _, templates, _ = read_locale("en-templates")
    changes: dict[str, dict[str, str]] = {}
    problems: list[str] = []
    unsure = 0
    for f in files:
        wb = load_workbook(f, read_only=True)
        for ws in wb.worksheets:
            m = SHEET_RE.search(ws.title)
            if not m or m.group(1) not in LANGS:
                continue
            lang = m.group(1)
            _, strings, _ = read_locale(lang)
            rows = ws.iter_rows(values_only=True)
            header = [str(h or "").strip() for h in next(rows)]
            try:
                k_col, fix_col, st_col = (header.index(h) for h in ("Key (do not edit)", "Corrected translation", "Status"))
            except ValueError:
                problems.append(f"{f.name} / {ws.title}: columns were renamed, sheet skipped")
                continue
            for n, row in enumerate(rows, start=2):
                key = row[k_col] if k_col < len(row) else None
                fix = row[fix_col] if fix_col < len(row) else None
                status = row[st_col] if st_col < len(row) else None
                if status == "Unsure":
                    unsure += 1
                if fix is None or not str(fix).strip():
                    continue
                fix = str(fix).strip()
                where = f"{f.name} / {ws.title} row {n}"
                if key not in strings:
                    problems.append(f"{where}: unknown key {key!r}, skipped")
                    continue
                english = english_for(key, templates)
                if placeholders(fix) != placeholders(english):
                    problems.append(f"{where}: placeholders must be {' '.join(placeholders(english)) or 'none'}, "
                                    f"got {' '.join(placeholders(fix)) or 'none'}; skipped")
                    continue
                if fix != strings[key]:
                    changes.setdefault(lang, {})[key] = fix

    total = sum(len(v) for v in changes.values())
    for lang, fixes in changes.items():
        print(f"{LANGS[lang]} ({lang}): {len(fixes)} correction(s)")
        if not dry_run:
            head, strings, tail = read_locale(lang)
            strings.update(fixes)
            write_locale(lang, head, strings, tail)
    for p in problems:
        print("  skipped:", p)
    if unsure:
        print(f"{unsure} row(s) are marked Unsure; read their reviewer notes.")
    print(f"{total} correction(s) {'found (dry run, nothing written)' if dry_run else 'written'}; {len(problems)} skipped.")
    if total and not dry_run:
        for script in ("export:i18n", "check:i18n"):
            r = subprocess.run(["npm", "run", "-s", script], cwd=WEB)
            if r.returncode:
                print(f"npm run {script} failed; fix the issue above before committing.")
                return 1
    return 1 if problems else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    ex = sub.add_parser("export", help="write review workbooks")
    ex.add_argument("--out", type=Path, default=Path("translation-review"))
    ex.add_argument("--lang", default=",".join(LANGS), help="comma-separated codes, e.g. hi,ta")
    im = sub.add_parser("import", help="apply corrections from reviewed workbooks")
    im.add_argument("files", nargs="+", type=Path)
    im.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if a.cmd == "export":
        langs = [x.strip() for x in a.lang.split(",") if x.strip()]
        bad = [x for x in langs if x not in LANGS]
        if bad:
            ap.error(f"unknown language code(s): {', '.join(bad)}")
        for p in export(a.out, langs):
            print("wrote", p)
        return 0
    return import_files(a.files, a.dry_run)


if __name__ == "__main__":
    sys.exit(main())
