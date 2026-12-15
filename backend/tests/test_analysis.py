from datetime import date

from app.models import OwnershipTransfer
from app.services.analysis import analyse_title_chain, grade_for


def t(seq, d, frm, to, typ="Sale deed"):
    return OwnershipTransfer(seq=seq, transfer_date=d, transfer_type=typ, from_party=frm, to_party=to, deed_no=f"D{seq}", registration_office="SRO", mutated=True)


def test_continuous_chain():
    ch = analyse_title_chain([t(1, date(1990, 1, 1), "A Rao", "B Rao"), t(2, date(2000, 1, 1), "B Rao", "C Rao"), t(3, date(2010, 1, 1), "C Rao", "D Rao")], "D Rao")
    assert ch["complete"] and not ch["breaks"] and ch["owner_consistent"]


def test_chain_break_and_owner_mismatch():
    ch = analyse_title_chain([t(1, date(1990, 1, 1), "A Rao", "B Rao"), t(2, date(2000, 1, 1), "X Stranger", "C Rao")], "Someone Else")
    assert len(ch["breaks"]) == 1 and ch["owner_consistent"] is False and not ch["complete"]


def test_short_chain_flagged():
    ch = analyse_title_chain([t(1, date(2015, 1, 1), "A Rao", "B Rao")], "B Rao")
    assert ch["covers_window"] is False


def test_grades():
    assert grade_for(0) == ("LOW", "CLEAR")
    assert grade_for(30) == ("MEDIUM", "CONDITIONAL")
    assert grade_for(50)[0] == "HIGH" and grade_for(90)[0] == "CRITICAL"


def test_assessment_api(client, user_headers, prop):
    a = client.post(f"/api/properties/{prop['id']}/assess", headers=user_headers).json()
    assert 0 <= a["score"] <= 100 and a["verdict"] in ("CLEAR", "CONDITIONAL", "NOT_RECOMMENDED")
    assert a["based_on_mock_data"] is True and "SAMPLE" in a["summary"]
    assert client.get(f"/api/properties/{prop['id']}/assessment", headers=user_headers).json()["id"] == a["id"]


def test_fraud_signals_found_across_parcels(client, user_headers):
    """Across many synthetic parcels, every risk pathway must be exercised."""
    codes, grades = set(), set()
    for i in range(80):
        p = client.post("/api/properties/retrieve", headers=user_headers, json={"state": "Telangana", "district": "Hyderabad", "village": "Madhapur", "survey_no": f"{i + 1}/A"}).json()["property"]
        a = client.post(f"/api/properties/{p['id']}/assess?use_ai=false", headers=user_headers).json()
        codes |= {f["code"] for f in a["factors"]}
        grades.add(a["grade"])
    assert {"ACTIVE_MORTGAGE", "PENDING_LITIGATION", "OWNER_MISMATCH", "CHAIN_BREAK"} <= codes
    assert any(c.startswith("FRAUD_") for c in codes)
    assert {"LOW", "MEDIUM"} <= grades and grades & {"HIGH", "CRITICAL"}


def test_verify_owner(client, user_headers, prop):
    v = client.post(f"/api/properties/{prop['id']}/verify-owner", headers=user_headers, json={"claimed_owner": prop["current_owner"]}).json()
    assert v["result"] in ("MATCH", "PARTIAL")
    v = client.post(f"/api/properties/{prop['id']}/verify-owner", headers=user_headers, json={"claimed_owner": "Zzz Nobody Qqq"}).json()
    assert v["result"] == "NO_MATCH"
