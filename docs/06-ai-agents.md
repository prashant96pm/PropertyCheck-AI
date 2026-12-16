# 6. AI: BhuVani assistant and AI workflows

All AI runs on **Gemini through Vertex AI** (`google-genai` SDK, `vertexai=True`). Configure `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION` (default `asia-south1`) and Application Default Credentials (Cloud Run service account with `roles/aiplatform.user`). `GEMINI_API_KEY` works for local development. Model via `GEMINI_MODEL` (default `gemini-3.8-flash`). With neither configured, every AI feature falls back to deterministic logic and the UI says so.

## BhuVani (Terra-inspired property assistant)
`backend/app/ai/agent.py`

**Loop**: user message → persisted → system prompt + memory context + last 16 turns → Gemini with automatic function calling (≤ 8 tool calls) → answer persisted with `tool_calls` and `citations`.

| Tool | What it does |
|---|---|
| find_property(state, district, village, survey_no) | Resolves and retrieves a parcel; sets it as the conversation's active property |
| get_land_records(property_id, record_types) | Records with provenance |
| get_title_chain(property_id, years) | Chain analysis |
| get_encumbrances(property_id) | Charges from EC |
| search_litigation(property_id) | Court cases |
| get_risk_assessment(property_id, refresh) | Score, verdict, factors, fraud signals |
| verify_owner(claimed_owner, property_id) | Ownership match |
| check_coverage(state) | Live vs sample coverage |
| remember_fact(fact) | Saves long-term memory |

**Guardrails in the system prompt**: use tools for facts, never invent survey/deed/case numbers, cite record type + reference, disclose SAMPLE data, declare gaps and how to cure them, information not legal advice.

**Persistent property memory**: (1) `memory_facts` for the user (global) and per property; (2) the last messages of up to two earlier conversations about the same property; (3) the active property's identity and data source. All are injected into the system prompt each turn. Users can view and delete memories on the Ask BhuVani page.

**Fallback engine** (no Gemini): intent routing over the same tools (owner, title/history, encumbrance/mortgage, litigation, risk/safety, records, "is X the owner", "remember that…", coverage) and parcel resolution from text ("Karnataka, Bengaluru Urban, village Hebbal, survey no 42/1").

## Other AI workflows
| Workflow | Where | AI role | Fallback |
|---|---|---|---|
| Risk narrative | `analysis.run_assessment` | Gemini writes a 120-180 word due-diligence summary from the computed risk JSON only | Template summary |
| Document OCR | `documents.extract_text` | Gemini multimodal transcription of scanned PDFs/images (any Indian language) | pdfplumber text / Tesseract |
| Document extraction | `documents.ai_extract` | Gemini JSON mode: doc type, parties, survey/khata/registration no., consideration, red flags, summary | Regex extractors + keyword classifier |
| Fraud detection | `analysis.compute_risk` | Deterministic rules (auditable); AI only explains | n/a |

## Evaluation plan
- Golden set of synthetic parcels per scenario (clean, mortgage, litigation, mutation pending, chain break, rapid flip) → expected factor codes (`tests/test_analysis.py` covers the rule paths).
- Assistant: scripted questions per scenario; assert tool selection and that every survey/deed number in the answer exists in the cited records (hallucination check).
- Extraction: labelled deed/EC samples; field-level precision/recall.
