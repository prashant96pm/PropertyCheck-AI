# Turn on Gemini for BhuVani

BhuVani works without AI: a built-in rules engine answers set questions (owner, title chain,
mortgages, court cases, risk) from the records. With Gemini turned on it understands free-form
questions, typed or spoken, in English and all 12 Indian languages. It still answers only from
PropertyCheck AI's own tools, cites every record and labels sample data.
If a Gemini call fails, BhuVani falls back to the rules engine for that answer.

| Setting | Default | What it does |
|---|---|---|
| `AI_ENABLED` | `true` in code, `false` in the deploy templates | Master switch |
| `GOOGLE_CLOUD_PROJECT` | empty | Use Gemini through Vertex AI in this project (recommended) |
| `GEMINI_LOCATION` | `global` | Vertex AI location. `global` offers every current model; a region such as `asia-south1` keeps processing in India where the model is offered there |
| `GEMINI_API_KEY` | empty | Use the Gemini API instead of Vertex AI (local development) |
| `GEMINI_MODEL` | `gemini-3.8-flash` | Current stable Flash model on Vertex AI |
| `GEMINI_THINKING_LEVEL` | `low` | `minimal`, `low`, `medium` or `high`. Higher is slower and costs more |
| `GEMINI_TIMEOUT_SECONDS` | `45` | Per-call timeout |

## Route B: Cloud Run (recommended)

`deploy/gcp-setup.sh base` already enables the Vertex AI API (`aiplatform.googleapis.com`) and gives
the backend's service account the **Vertex AI User** role. Nothing else is needed; no API key.

1. Make sure billing is on for the project (Console → Billing).
2. Redeploy with AI on:
   ```bash
   PROJECT=my-project AI_ENABLED=true ./deploy/gcp-setup.sh deploy
   ```
   The deploy sets `GOOGLE_CLOUD_PROJECT` for the backend automatically.
3. Sign in as a platform admin → **Administration** → **Test Gemini**. It makes two small calls
   and shows whether a plain reply and a tool call work. The header then shows
   "AI backend: vertex-ai", and BhuVani's chat shows "Gemini · vertex-ai".

## Route A: one server with Docker Compose

On a **Google Compute Engine VM**: give the VM a service account with the Vertex AI User role
(`roles/aiplatform.user`), enable the Vertex AI API, then in `deploy/production.env` set:

```
AI_ENABLED=true
GOOGLE_CLOUD_PROJECT=my-project
```

On **any other server**, use an API key instead: create one in Google AI Studio, then set
`AI_ENABLED=true` and `GEMINI_API_KEY=...` in `deploy/production.env` (never commit that file).
Use a paid-tier key for production; check the Gemini API terms for how prompts are handled.

Restart the backend (`docker compose -f docker-compose.prod.yml up -d backend`) and use
**Test Gemini** as above, or run inside the container:

```bash
docker compose -f docker-compose.prod.yml exec backend python -m app.ai.check
```

## Local development

Put `GEMINI_API_KEY=...` (or `GOOGLE_CLOUD_PROJECT=...` after `gcloud auth application-default login`)
in `backend/.env`, then run `python -m app.ai.check` from `backend/`.

## Troubleshooting

| Test Gemini says | Fix |
|---|---|
| `PERMISSION_DENIED` | Give the service account the Vertex AI User role, and enable the Vertex AI API |
| `NOT_FOUND` for the model | Set `GEMINI_LOCATION=global`, or pick a model offered in your region |
| `RESOURCE_EXHAUSTED` | Quota reached; request more Vertex AI quota or try again later |
| `API key not valid` | Create a new key in AI Studio and update `GEMINI_API_KEY` |
| "did not call the tool" | Try `GEMINI_THINKING_LEVEL=medium` |

## Privacy

When Gemini is on, the text needed to answer (the question, recent conversation and the records
BhuVani looks up) is sent to Google. The privacy policy already says so. Vertex AI does not use
customer data to train Google's models.
