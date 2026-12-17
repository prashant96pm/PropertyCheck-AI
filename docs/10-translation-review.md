# Translation review kit

The 12 Indian-language packs in `web/src/lib/locales/` were machine-drafted. This kit lets native
speakers review them in Excel or Google Sheets, without touching code, and brings their fixes back
into the app.

## 1. Export the workbooks

```bash
pip install openpyxl            # once
python web/scripts/translation_review.py export --out translation-review
# or only some languages:
python web/scripts/translation_review.py export --out translation-review --lang hi,ta
```

This writes one workbook per language (`propertycheck-translations-hi.xlsx`, ...) to send to each
reviewer, and `propertycheck-translations-all.xlsx` with every language. `translation-review/` is
gitignored.

Each language sheet lists every string with:

| Column | Who fills it | What it holds |
|---|---|---|
| Where it appears | export | App screens, Risk explanations, PDF report, Ask BhuVani answers, Watchlist alerts, Names and place terms |
| English | export | The source text |
| Current translation | export | What the app shows today |
| Status | reviewer | OK, Needs fix or Unsure |
| Corrected translation | reviewer | The full corrected text, only when it needs a fix |
| Reviewer note | reviewer | Questions or context |
| Must keep | export | `{placeholders}` the text has to keep, such as `{date}` |
| Auto check | export | `Same as English` or `Placeholders differ`, highlighted pink |
| Key (do not edit) | export | Used to match the row on import |

The **How to review** sheet has the instructions, a worked example and a progress table per language.

## 2. Import the corrections

```bash
python web/scripts/translation_review.py import reviewed-hi.xlsx reviewed-ta.xlsx --dry-run
python web/scripts/translation_review.py import reviewed-hi.xlsx reviewed-ta.xlsx
```

Only the **Corrected translation** column is imported. A correction is skipped, and listed, when its
key is unknown or its placeholders differ from the English. After writing, the script runs
`npm run export:i18n` (backend copies for alerts, PDF and BhuVani) and `npm run check:i18n`.
Review the diff in `web/src/lib/locales/`, then commit.

Rows marked **Unsure** are counted in the output so you can read their notes and follow up with the
reviewer.
