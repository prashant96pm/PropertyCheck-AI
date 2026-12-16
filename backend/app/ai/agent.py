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
from app.models import Conversation, MemoryFact, Message, Property, User
from app.services import analysis
from app.services import records as rs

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
    """Deterministic answers when Gemini is not configured. Uses the same tools."""
    m = message.lower()
    if m.startswith("remember") or "remember that" in m:
        fact = re.sub(r"^(please\s+)?remember( that)?\s*", "", message, flags=re.I).strip()
        ctx.remember_fact(fact)
        return f"Noted. I'll remember: \"{fact}\"."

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
                        return f"I couldn't retrieve that parcel: {res['error']}"
        if not ctx.conversation.property_id:
            if st or "coverage" in m or "which states" in m:
                cov = ctx.check_coverage(st.name if st else "")["coverage"]
                rows = "\n".join(f"- {c['state']}: {c['ror_name']}, EC, {c['urban_record']} ({'live' if c['live'] else 'mock data'})" for c in cov[:25])
                return f"Here's the record coverage:\n{rows}\n\nTo look up a parcel, give me the state, district, village and survey number."
            return ("I can look up land records, trace a 30-year title chain, check encumbrances and court cases, score legal risk and verify an owner. "
                    "Tell me the property's state, district, village and survey number (for example: \"Karnataka, Bengaluru Urban, village Hebbal, survey no 42/1\"), "
                    "or open a property and ask me from its page.")

    prop = ctx._prop(None)
    mock = " (SAMPLE data, not a government record)" if prop.is_mock else ""
    parts = []
    owner_q = any(k in m for k in ["owner", "who owns", "belongs", "verify"])
    claimed = re.search(r"(?i:is|does)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)+)\s+(?:the\s+)?(?:owner|own)", message)
    if claimed:
        v = ctx.verify_owner(claimed.group(1))
        parts.append(f"**Ownership check for {claimed.group(1)}: {v['result']}**{mock}\n" + "\n".join(
            f"- {c['source']}: {c['owner_of_record']} ({'match' if c['match'] else 'no match'}, {c['similarity']:.0%})" for c in v["checks"]))
    elif owner_q:
        recs = ctx.get_land_records("", ["ROR", "SALE_DEED"])["records"]
        lines = [f"- {r['local_name']} ({r['source_reference']}): {r['data'].get('owner') or r['data'].get('purchaser')}" for r in recs]
        parts.append(f"**Owner of record**{mock}\n" + "\n".join(lines))
    if any(k in m for k in ["title", "chain", "history", "previous owner", "30 year", "30-year"]):
        ch = ctx.get_title_chain()
        lines = [f"{l['seq']}. {l['date']}: {l['type']}, {l['from']} → {l['to']} (deed {l['deed_no']}, {_fmt_inr(l['consideration_inr'])})" for l in ch["links"]]
        status = "continuous" if not ch["breaks"] else f"{len(ch['breaks'])} break(s) found"
        parts.append(f"**Title chain** since {ch['covered_from']} ({status}, completeness {ch['completeness_score']}/100){mock}\n" + "\n".join(lines))
    if any(k in m for k in ["encumbrance", "mortgage", "loan", "charge", "lien", " ec"]) or m.startswith("ec"):
        es = ctx.get_encumbrances()["encumbrances"]
        if not es:
            parts.append(f"**Encumbrances:** none recorded in the EC period{mock}.")
        else:
            parts.append(f"**Encumbrances**{mock}\n" + "\n".join(f"- {e['kind'].title()} to {e['holder']}, {_fmt_inr(e['amount_inr'])}, {e['created_on']} → {e['released_on'] or 'ACTIVE'} (deed {e['deed_no']})" for e in es))
    if any(k in m for k in ["court", "case", "litigation", "dispute", "suit"]):
        cs = ctx.search_litigation()["cases"]
        parts.append(f"**Litigation**{mock}\n" + ("\n".join(f"- {c['case_no']} {c['case_type']} at {c['court']}: {c['status']}" for c in cs) if cs else "- No cases found in the checked courts."))
    if any(k in m for k in ["risk", "safe", "buy", "fraud", "red flag", "should i", "verdict", "score", "lend"]) or not parts:
        ra = ctx.get_risk_assessment()
        top = "\n".join(f"- [{f['severity'].upper()}] {f['title']}: {f['detail']}" for f in ra["factors"][:6]) or "- No risk factors found."
        parts.append(f"**Risk score {ra['score']}/100 ({ra['grade']}), verdict: {ra['verdict'].replace('_', ' ')}**{mock}\n{top}")
    if any(k in m for k in ["record", "document", "rtc", "7/12", "khata", "patta", "deed", "khatauni"]) and not owner_q:
        recs = ctx.get_land_records()["records"]
        parts.append("**Available records**\n" + "\n".join(f"- {r['local_name']} ({r['source_reference']}), {r['source_office']}" for r in recs))
    parts.append("_This is information from the records above, not legal advice. Get an advocate's title opinion before you transact._")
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
