"""BhuVani, the PropertyCheck AI property assistant.

A tool-using agent over the platform's own data: it resolves parcels, pulls records,
traces the title chain, checks encumbrances and litigation, scores risk, verifies
owners and remembers facts across conversations. With Gemini configured it uses
function calling; without it, a deterministic intent router answers from the same tools.
Every answer carries citations to the records it used.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import llm
from app.connectors.registry import coverage
from app.connectors.states import STATES, resolve_state
from app.i18n import Translator, delocalize, group_in, infer_params
from app.models import Conversation, MemoryFact, Message, Property, User
from app.services import analysis
from app.services import records as rs
from app.services.reports import VERDICT_LABEL

LANGUAGE_NAMES = {"hi": "Hindi", "bn": "Bengali", "mr": "Marathi", "te": "Telugu", "ta": "Tamil", "gu": "Gujarati", "kn": "Kannada",
                  "ml": "Malayalam", "or": "Odia", "pa": "Punjabi", "as": "Assamese", "kok": "Konkani"}

SYSTEM_PROMPT = """You are BhuVani, the property intelligence assistant inside PropertyCheck AI (India).
You help buyers, lenders, lawyers and officials understand land records: EC, RoR (RTC / 7/12 / Patta / Khatauni ...),
Khata, sale deeds, mutation, title chain, encumbrances, litigation, risk and fraud signals.
Rules:
- Use the tools to get facts. Never invent survey numbers, owners, deed numbers or court cases.
- Cite the record type and reference for each fact (e.g. "EC ref EC/2026/12345").
- If a record has is_mock=true, say clearly that it is SAMPLE data, not a government record.
- If data is missing, say what is missing and how to obtain it (e.g. certified copy from the Sub-Registrar).
- You give information, not legal advice; recommend an advocate's title opinion for transactions.
- When the user states a durable preference or fact (budget, purpose, family member names, lender), call remember_fact.
- Be concise. Use short paragraphs or bullet points. Amounts in INR with Indian formatting where possible.
- Questions may come from speech recognition and contain misheard words (e.g. "survey for to by one" for 42/1).
  Interpret them sensibly; if a survey number or name is unclear, ask the user to confirm it before looking it up.
- Answers may be read aloud: prefer plain sentences over tables, and spell out what each reference is.
"""


class AgentContext:
    def __init__(self, db: Session, user: User, conversation: Conversation):
        self.db = db
        self.user = user
        self.conversation = conversation
        self.citations: list[dict] = []
        self.tool_calls: list[dict] = []

    # -- helpers -----------------------------------------------------------
    def _prop(self, property_id: str | None) -> Property | None:
        pid = property_id or self.conversation.property_id
        return self.db.get(Property, pid) if pid else None

    def _cite(self, prop: Property, kind: str, ref: str | None = None, office: str | None = None):
        c = {"property_id": prop.id, "kind": kind, "reference": ref, "office": office, "is_mock": prop.is_mock}
        if c not in self.citations:
            self.citations.append(c)

    def _log(self, name: str, args: dict):
        self.tool_calls.append({"tool": name, "args": args})

    # -- tools (docstrings + type hints become Gemini function declarations) --
    def find_property(self, state: str, district: str, village: str, survey_no: str) -> dict:
        """Find a land parcel by its revenue coordinates and retrieve its records. Sets it as the active property.

        Args:
            state: State name or code, e.g. "Karnataka" or "KA".
            district: District name, e.g. "Bengaluru Urban".
            village: Village / locality name.
            survey_no: Survey / gut / khasra number, e.g. "42/1".
        """
        self._log("find_property", {"state": state, "district": district, "village": village, "survey_no": survey_no})
        try:
            q = rs.normalise_query(state, district, village, survey_no)
            prop = rs.retrieve_property(self.db, q, self.user.id)
        except Exception as e:
            return {"error": str(e)}
        self.conversation.property_id = prop.id
        self.db.commit()
        self._cite(prop, "property", prop.ulpin)
        return rs.serialize_property(prop, brief=True)

    def get_land_records(self, property_id: str = "", record_types: list[str] | None = None) -> dict:
        """Get retrieved land records (EC, RoR such as RTC / 7/12 / Patta, KHATA, SALE_DEED, MUTATION, SURVEY_SKETCH) for a property.

        Args:
            property_id: Property id; empty means the active property.
            record_types: Optional filter, e.g. ["EC", "ROR", "KHATA"].
        """
        self._log("get_land_records", {"property_id": property_id, "record_types": record_types})
        prop = self._prop(property_id)
        if not prop:
            return {"error": "No property selected. Ask the user for state, district, village and survey number."}
        out = []
        for r in rs.get_records(self.db, prop, record_types or None):
            self._cite(prop, r.local_name, r.source_reference, r.source_office)
            out.append(rs.serialize_record(r))
        return {"property": rs.serialize_property(prop, brief=True), "records": out}

    def get_title_chain(self, property_id: str = "", years: int = 30) -> dict:
        """Trace the ownership chain (default 30 years) and report breaks, gaps and owner consistency.

        Args:
            property_id: Property id; empty means the active property.
            years: Search window in years.
        """
        self._log("get_title_chain", {"property_id": property_id, "years": years})
        prop = self._prop(property_id)
        if not prop:
            return {"error": "No property selected."}
        state = STATES[prop.state_code]
        ror = next(iter(rs.get_records(self.db, prop, ["ROR"])), None)
        chain = analysis.analyse_title_chain(rs.get_transfers(self.db, prop), (ror.data or {}).get("owner") if ror else prop.current_owner, years)
        for link in chain["links"]:
            self._cite(prop, "Deed", link["deed_no"], link["office"])
        chain["is_mock"] = prop.is_mock
        chain["ror_name"] = state.ror_name
        return chain

    def get_encumbrances(self, property_id: str = "") -> dict:
        """List mortgages, charges and liens (active and released) from the Encumbrance Certificate.

        Args:
            property_id: Property id; empty means the active property.
        """
        self._log("get_encumbrances", {"property_id": property_id})
        prop = self._prop(property_id)
        if not prop:
            return {"error": "No property selected."}
        ec = next(iter(rs.get_records(self.db, prop, ["EC"])), None)
        if ec:
            self._cite(prop, "Encumbrance Certificate", ec.source_reference, ec.source_office)
        return {"is_mock": prop.is_mock, "encumbrances": [rs.serialize_encumbrance(e) for e in rs.get_encumbrances(self.db, prop)]}

    def search_litigation(self, property_id: str = "") -> dict:
        """List court cases linked to the property or its owners.

        Args:
            property_id: Property id; empty means the active property.
        """
        self._log("search_litigation", {"property_id": property_id})
        prop = self._prop(property_id)
        if not prop:
            return {"error": "No property selected."}
        cases = rs.get_litigation(self.db, prop)
        for c in cases:
            self._cite(prop, "Court case", c.case_no, c.court)
        return {"is_mock": prop.is_mock, "cases": [rs.serialize_litigation(c) for c in cases]}

    def get_risk_assessment(self, property_id: str = "", refresh: bool = False) -> dict:
        """Get the legal risk score (0-100, higher is riskier), verdict, risk factors and fraud signals.

        Args:
            property_id: Property id; empty means the active property.
            refresh: Re-run the assessment instead of using the latest one.
        """
        self._log("get_risk_assessment", {"property_id": property_id, "refresh": refresh})
        prop = self._prop(property_id)
        if not prop:
            return {"error": "No property selected."}
        ra = None if refresh else analysis.latest_assessment(self.db, prop.id)
        ra = ra or analysis.run_assessment(self.db, prop, self.user.id, use_ai=False)
        self._cite(prop, "Risk assessment", ra.id)
        out = analysis.serialize_assessment(ra)
        out.pop("title_chain", None)
        return out

    def verify_owner(self, claimed_owner: str, property_id: str = "") -> dict:
        """Check whether a named person is the owner of record across RoR, municipal record and latest deed.

        Args:
            claimed_owner: Name of the person claiming ownership.
            property_id: Property id; empty means the active property.
        """
        self._log("verify_owner", {"claimed_owner": claimed_owner, "property_id": property_id})
        prop = self._prop(property_id)
        if not prop:
            return {"error": "No property selected."}
        v = analysis.verify_ownership(self.db, prop, claimed_owner, self.user.id, self.user.org_id)
        self._cite(prop, "Ownership verification", v.id)
        return {"result": v.result, "match_score": v.match_score, **v.details}

    def check_coverage(self, state: str = "") -> dict:
        """Report which states/documents are supported and whether data is live or mock.

        Args:
            state: Optional state name or code.
        """
        self._log("check_coverage", {"state": state})
        cov = coverage()
        st = resolve_state(state) if state else None
        return {"coverage": [c for c in cov if not st or c["state_code"] == st.code]}

    def remember_fact(self, fact: str) -> dict:
        """Save a durable fact or preference about the user or the active property for future conversations.

        Args:
            fact: The fact to remember, in one sentence.
        """
        self._log("remember_fact", {"fact": fact})
        self.db.add(MemoryFact(user_id=self.user.id, property_id=self.conversation.property_id, fact=fact[:500], source_conversation_id=self.conversation.id))
        self.db.commit()
        return {"saved": True}

    def tools(self):
        return [self.find_property, self.get_land_records, self.get_title_chain, self.get_encumbrances, self.search_litigation,
                self.get_risk_assessment, self.verify_owner, self.check_coverage, self.remember_fact]


# ---------------------------------------------------------------------------
def memory_context(db: Session, user: User, conversation: Conversation) -> str:
    facts = list(db.scalars(select(MemoryFact).where(MemoryFact.user_id == user.id).order_by(MemoryFact.created_at.desc()).limit(30)))
    lines = []
    general = [f.fact for f in facts if f.property_id is None]
    scoped = [f.fact for f in facts if conversation.property_id and f.property_id == conversation.property_id]
    if general:
        lines.append("Things you remember about this user:\n- " + "\n- ".join(general))
    if conversation.property_id:
        prop = db.get(Property, conversation.property_id)
        if prop:
            lines.append(f"Active property: {prop.id} | Sy. No. {prop.survey_no}, {prop.village}, {prop.district}, {prop.state} | owner of record: {prop.current_owner} | {'MOCK DATA' if prop.is_mock else 'live source'}")
        if scoped:
            lines.append("Remembered about this property:\n- " + "\n- ".join(scoped))
        # Earlier conversations about the same property (persistent property memory)
        prev = db.scalars(select(Conversation).where(Conversation.user_id == user.id, Conversation.property_id == conversation.property_id,
                                                     Conversation.id != conversation.id).order_by(Conversation.updated_at.desc()).limit(2))
        for c in prev:
            msgs = c.messages[-4:]
            if msgs:
                lines.append(f"Earlier conversation '{c.title}':\n" + "\n".join(f"{m.role}: {m.content[:300]}" for m in msgs))
    return "\n\n".join(lines)


SURVEY_RE = re.compile(r"(?:survey|sy\.?|s\.?\s?no\.?|gut|khasra|plot)\s*(?:no\.?|number)?\s*[:#]?\s*([0-9][\w/\-]*)", re.I)


def _fmt_inr(v):
    return f"INR {v:,}" if v else "n/a"


def fallback_answer(ctx: AgentContext, message: str) -> str:
    """Deterministic answers when Gemini is not configured. Uses the same tools, and answers in the
    user's interface language (names and places through the glossary; numbers as recorded)."""
    t = Translator(ctx.user.preferred_language)
    n = t.loc
    said = message
    money = _fmt_inr if t.lang == "en" else (lambda v: "₹" + group_in(v) if v else "-")
    # Place names typed in the user's script are matched against the records' English spelling.
    message = delocalize(message, t.lang)
    m = message.lower()
    if m.startswith("remember") or "remember that" in m:
        fact = re.sub(r"^(please\s+)?remember( that)?\s*", "", said, flags=re.I).strip()
        ctx.remember_fact(fact)
        return t("bot.noted", {"fact": fact})

    if not ctx.conversation.property_id:
        st = next((s for s in STATES.values() if s.name.lower() in m), None)
        sm = SURVEY_RE.search(message)
        if st and sm:
            district = next((d.name for d in st.districts if d.name.split(" (")[0].lower() in m), None)
            q = select(Property).where(Property.state_code == st.code, Property.survey_no == sm.group(1).upper())
            if district:
                q = q.where(Property.district == district)
            prop = ctx.db.scalars(q.limit(1)).first()
            if prop:
                ctx.conversation.property_id = prop.id
                ctx.db.commit()
            elif district:
                vil = re.search(r"village\s+([A-Za-z ]+?)(?:,|\.|$| in )", message, re.I)
                if vil:
                    res = ctx.find_property(st.name, district, vil.group(1).strip(), sm.group(1))
                    if "error" in res:
                        return t("bot.retrieve_failed", {"error": res["error"]})
        if not ctx.conversation.property_id:
            if st or "coverage" in m or "which states" in m:
                cov = ctx.check_coverage(st.name if st else "")["coverage"]
                rows = "\n".join(t("bot.coverage_row", {"state": n(c["state"]), "ror": n(c["ror_name"]), "urban": n(c["urban_record"]),
                                                       "status": t("bot.live" if c["live"] else "bot.mock")}) for c in cov[:25])
                return t("bot.coverage", {"rows": rows})
            return t("bot.intro")

    prop = ctx._prop(None)
    mock = t("bot.mock_suffix") if prop.is_mock else ""
    parts = []
    owner_q = any(k in m for k in ["owner", "who owns", "belongs", "verify"])
    claimed = re.search(r"(?i:is|does)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)+)\s+(?:the\s+)?(?:owner|own)", message)
    if claimed:
        v = ctx.verify_owner(claimed.group(1))
        parts.append(t("bot.ownership_check", {"name": n(claimed.group(1)), "result": v["result"] if t.lang == "en" else t(f"verify.{v['result']}", None, v["result"]), "mock": mock}) + "\n" + "\n".join(
            t("bot.check_row", {"source": n(c["source"]), "owner": n(c["owner_of_record"]), "match": t("bot.match" if c["match"] else "bot.no_match"),
                                "pct": round(c["similarity"] * 100)}) for c in v["checks"]))
    elif owner_q:
        recs = ctx.get_land_records("", ["ROR", "SALE_DEED"])["records"]
        lines = [t("bot.owner_row", {"record": n(r["local_name"]), "ref": r["source_reference"], "owner": n(r["data"].get("owner") or r["data"].get("purchaser"))}) for r in recs]
        parts.append(t("bot.owner_title", {"mock": mock}) + "\n" + "\n".join(lines))
    if any(k in m for k in ["title", "chain", "history", "previous owner", "30 year", "30-year"]):
        ch = ctx.get_title_chain()
        lines = [t("bot.chain_row", {"seq": l["seq"], "date": l["date"], "type": n(l["type"]), "from": n(l["from"]), "to": n(l["to"]), "deed": l["deed_no"],
                                     "amount": money(l["consideration_inr"])}) for l in ch["links"]]
        status = t("bot.continuous") if not ch["breaks"] else t("bot.breaks", {"n": len(ch["breaks"])})
        parts.append(t("bot.chain_title", {"from": ch["covered_from"], "status": status, "score": ch["completeness_score"], "mock": mock}) + "\n" + "\n".join(lines))
    if any(k in m for k in ["encumbrance", "mortgage", "loan", "charge", "lien", " ec"]) or m.startswith("ec"):
        es = ctx.get_encumbrances()["encumbrances"]
        if not es:
            parts.append(t("bot.enc_none", {"mock": mock}))
        else:
            parts.append(t("bot.enc_title", {"mock": mock}) + "\n" + "\n".join(
                t("bot.enc_row", {"kind": e["kind"].title() if t.lang == "en" else t(f"kind.{e['kind']}", None, e["kind"]), "holder": n(e["holder"]),
                                  "amount": money(e["amount_inr"]), "from": e["created_on"], "to": e["released_on"] or t("bot.active"), "deed": e["deed_no"]}) for e in es))
    if any(k in m for k in ["court", "case", "litigation", "dispute", "suit"]):
        cs = ctx.search_litigation()["cases"]
        parts.append(t("bot.lit_title", {"mock": mock}) + "\n" + ("\n".join(
            t("bot.lit_row", {"case": c["case_no"], "type": n(c["case_type"]), "court": n(c["court"]), "status": t(c["status"], None, c["status"])}) for c in cs)
            if cs else t("bot.lit_none")))
    if any(k in m for k in ["risk", "safe", "buy", "fraud", "red flag", "should i", "verdict", "score", "lend"]) or not parts:
        ra = ctx.get_risk_assessment()

        def detail(f):
            params = f.get("params") or infer_params(f"detail.{f['code']}", f["detail"])
            if not params:
                return f["detail"]
            q = {k: n(v) if isinstance(v, str) and k != "kind" else v for k, v in params.items()}
            if q.get("kind"):
                q["kind"] = t(f"kind.{q['kind']}", None, q["kind"])
            return t.own(f"detail.{f['code']}", q, f["detail"])

        top = "\n".join(t("bot.risk_row", {"sev": t(f"severity.{f['severity']}", None, f["severity"]).upper(), "title": t(f"factor.{f['code']}", None, f["title"]),
                                           "detail": detail(f)}) for f in ra["factors"][:6]) or t("bot.risk_none")
        verdict = t(VERDICT_LABEL.get(ra["verdict"], ""), None, ra["verdict"].replace("_", " ")) if t.lang != "en" else ra["verdict"].replace("_", " ")
        parts.append(t("bot.risk_title", {"score": ra["score"], "grade": ra["grade"] if t.lang == "en" else t(f"grade.{ra['grade']}", None, ra["grade"]),
                                          "verdict": verdict, "mock": mock}) + "\n" + top)
    if any(k in m for k in ["record", "document", "rtc", "7/12", "khata", "patta", "deed", "khatauni"]) and not owner_q:
        recs = ctx.get_land_records()["records"]
        parts.append(t("bot.records_title") + "\n" + "\n".join(t("bot.records_row", {"record": n(r["local_name"]), "ref": r["source_reference"], "office": n(r["source_office"])}) for r in recs))
    parts.append(t("bot.disclaimer"))
    return "\n\n".join(parts)


def run_turn(db: Session, user: User, conversation: Conversation, message: str) -> Message:
    ctx = AgentContext(db, user, conversation)
    db.add(Message(conversation_id=conversation.id, role="user", content=message))
    db.commit()
    history = [(m.role, m.content) for m in conversation.messages[:-1][-16:]]
    system = SYSTEM_PROMPT
    lang = LANGUAGE_NAMES.get(user.preferred_language or "en")
    if lang:
        system += (f"\n\nThe user's interface language is {lang}. Reply in {lang} in its native script unless the user writes in another language. "
                   "Keep names, survey numbers, deed numbers and amounts exactly as they appear in the records.")
    mem = memory_context(db, user, conversation)
    if mem:
        system += "\n\n" + mem
    answer = llm.chat_with_tools(system, history, message, ctx.tools()) if llm.enabled() else None
    engine = "gemini" if answer else "rules"
    if not answer:
        answer = fallback_answer(ctx, message)
    if conversation.title == "New conversation":
        conversation.title = message[:60] + ("…" if len(message) > 60 else "")
    conversation.updated_at = datetime.now(timezone.utc)
    msg = Message(conversation_id=conversation.id, role="assistant", content=answer,
                  tool_calls=[{**t, "engine": engine} for t in ctx.tool_calls], citations=ctx.citations)
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return msg
