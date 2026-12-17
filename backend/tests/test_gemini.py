"""Gemini wiring, without network: the SDK call is replaced by a fake that behaves like
automatic function calling (it runs BhuVani's tools and returns text)."""
from app.ai import agent, llm


def test_gemini_answer_uses_tools_and_cites(client, user_headers, prop, monkeypatch):
    seen = {}

    def fake_chat(system, history, message, tools):
        seen["system"] = system
        by_name = {t.__name__: t for t in tools}
        ra = by_name["get_risk_assessment"]()
        ch = by_name["get_title_chain"]()
        return f"Risk score {ra['score']}; {len(ch['links'])} transfers traced."

    monkeypatch.setattr(llm, "enabled", lambda: True)
    monkeypatch.setattr(llm, "chat_with_tools", fake_chat)
    c = client.post("/api/assistant/conversations", headers=user_headers, json={"property_id": prop["id"]}).json()
    r = client.post(f"/api/assistant/conversations/{c['id']}/messages", headers=user_headers, json={"content": "Kya yeh zameen surakshit hai?"})
    assert r.status_code == 200, r.text
    m = r.json()["message"]
    assert m["content"].startswith("Risk score")
    assert {t["tool"] for t in m["tool_calls"]} == {"get_risk_assessment", "get_title_chain"}
    assert all(t["engine"] == "gemini" for t in m["tool_calls"])
    assert any(c["kind"] == "Risk assessment" for c in m["citations"])
    assert "speech" in seen["system"]  # voice questions may contain transcription errors


def test_gemini_failure_falls_back_to_rules(client, user_headers, prop, monkeypatch):
    monkeypatch.setattr(llm, "enabled", lambda: True)
    monkeypatch.setattr(llm, "chat_with_tools", lambda *a, **k: None)
    c = client.post("/api/assistant/conversations", headers=user_headers, json={"property_id": prop["id"]}).json()
    m = client.post(f"/api/assistant/conversations/{c['id']}/messages", headers=user_headers, json={"content": "Any mortgage?"}).json()["message"]
    assert "Encumbrances" in m["content"]
    assert all(t["engine"] == "rules" for t in m["tool_calls"])


def test_ai_check_reports_missing_config(client, admin_headers, user_headers):
    assert client.post("/api/admin/ai/check", headers=user_headers).status_code == 403
    r = client.post("/api/admin/ai/check", headers=admin_headers).json()
    assert r["ok"] is False and r["backend"] == "disabled" and r["error"]


def test_thinking_level_config():
    cfg = llm._config("sys")
    assert cfg.thinking_config is not None and str(cfg.thinking_config.thinking_level).endswith("LOW")
    assert agent.SYSTEM_PROMPT
