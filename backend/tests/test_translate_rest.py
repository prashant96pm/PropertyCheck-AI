"""Server-side translations: watchlist alerts and PDF reports."""
from app.i18n import Translator, normalize
from app.services.watch import change_items, describe_changes, render_change


BEFORE = {"owner": "A", "transfers": ["D1"], "active_encumbrances": [], "pending_cases": [], "grade": "LOW", "score": 10}
AFTER = {"owner": "B", "transfers": ["D1"], "active_encumbrances": ["mortgage|SBI|M1"], "pending_cases": [], "grade": "HIGH", "score": 60}


def test_change_items_keep_english_text():
    items = change_items(BEFORE, AFTER)
    assert {i["code"] for i in items} == {"OWNER_CHANGED", "ENCUMBRANCE_ADDED", "GRADE_CHANGED"}
    assert [i["text"] for i in items] == describe_changes(BEFORE, AFTER)


def test_alerts_render_in_hindi():
    items = {i["code"]: i for i in change_items(BEFORE, AFTER)}
    owner = render_change(items["OWNER_CHANGED"], "hi")
    assert "मालिक" in owner and "A" in owner and "B" in owner
    mort = render_change(items["ENCUMBRANCE_ADDED"], "hi")
    assert "SBI" in mort and "mortgage" not in mort
    # Unknown language falls back to English
    assert render_change(items["OWNER_CHANGED"], "xx") == items["OWNER_CHANGED"]["text"]


def test_translator_fallbacks():
    t = Translator("hi")
    assert t("pdf.no_such_key", fallback="Fallback") == "Fallback"
    assert t.own("alert.unknown", None, "x") == "अज्ञात" and Translator("en").own("alert.unknown", None, "x") == "x"
    assert normalize("HI") == "hi" and normalize("zz") == "en"


def test_notification_carries_structured_data(client, user_headers, prop):
    client.post(f"/api/watchlist/{prop['id']}", headers=user_headers)
    r = client.post(f"/api/watchlist/{prop['id']}/check", headers=user_headers)
    assert r.status_code == 200
    for n in client.get("/api/notifications", headers=user_headers).json():
        assert "data" in n
        if n["data"]:
            assert n["data"]["title"]["code"] == "title"
            assert all("code" in c and "params" in c for c in n["data"]["changes"])


def test_hindi_pdf_uses_indic_font(client, user_headers, prop):
    r = client.post(f"/api/properties/{prop['id']}/reports", headers=user_headers).json()
    pdf = client.get(f"/api/reports/{r['id']}/pdf?lang=hi", headers=user_headers)
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    assert b"Devanagari" in pdf.content
    assert "-hi.pdf" in pdf.headers.get("content-disposition", "")
    en = client.get(f"/api/reports/{r['id']}/pdf?lang=en", headers=user_headers)
    assert en.status_code == 200 and b"Devanagari" not in en.content
