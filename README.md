# TicketSense API — GitHub, Render, and Live Verification

**Status:** Public API deployed and tested. External evaluators can call `/tickets` without an API key. The live Groq-backed request returned a verified order response. This is a capstone demonstration using a deterministic mock Kartly order database, not a production customer service system.

## Links and ownership

| Item | Detail |
| --- | --- |
| Public API base URL | https://ticketsense-saurav.onrender.com |
| Health endpoint | https://ticketsense-saurav.onrender.com/healthz |
| Interactive API schema | https://ticketsense-saurav.onrender.com/docs |
| GitHub repository | https://github.com/viamox/ticketsense-saurav |
| Colab workbook | https://colab.research.google.com/drive/1-d6az06CmsXq8SaIZ-TDLQtYgESAhKEP |
| Capstone run results | [colab_results.md](colab_results.md) |
| GitHub owner / default branch | `viamox` / `master` |
| Render dashboard | https://dashboard.render.com/web/srv-dcqkkk5g1s2s738llh40 |
| Render workspace | `ticketsense` (Hobby) |
| Render web service | `ticketsense-saurav` |
| Render service ID | `srv-dcqkkk5g1s2s738llh40` |
| Runtime / instance / region | Python web service / Free / Singapore |

The Render workspace is separate from `oilwire-main`. There is no separate Render Project resource in this setup; the service belongs directly to the `ticketsense` workspace.

## Repository contents

| File | Purpose |
| --- | --- |
| `main.py` | FastAPI app, deterministic mock orders and policy, versioned intent classifier, guarded resolution agent, structured event logs |
| `requirements.txt` | FastAPI, Uvicorn, OpenAI client, Pydantic, and HTTPX dependencies |
| `README.md` | This deployment and test guide |
| `colab_results.md` | Passes 1–4 from the Colab notebook, including the final Run all summary |

The code uses `v2-fewshot` with `openai/gpt-oss-20b` for intent classification and `openai/gpt-oss-120b` for the resolution agent. Few-shot examples come from the notebook's POOL split. No Hugging Face download or external dataset is required at service startup. The order fixture is seeded and dated `2026-12-08`; order changes are in memory and reset on restart or redeploy.

## Render configuration

| Setting | Value |
| --- | --- |
| Repository | `https://github.com/viamox/ticketsense-saurav` |
| Branch | `master` |
| Auto deploy | Enabled on commits |
| Build command | `pip install -r requirements.txt` |
| Start command | `uvicorn main:app --host 0.0.0.0 --port $PORT` |
| Health check path | `/healthz` |
| Environment variable name | `GROQ_API_KEY` |

`GROQ_API_KEY` is stored only in the Render environment, not committed to GitHub or sent by API callers. The public ticket endpoint does not require a client credential.

The Free instance can sleep after inactivity, so its first request may take substantially longer than a warm request. Groq quota and rate limits are separate from Render availability; a failed model call produces a safe human escalation.

## API contract

### `GET /healthz`

Public readiness check. A healthy service returns HTTP 200:

```json
{"status":"ok"}
```

This checks that the app is serving requests; it does not call Groq.

### `POST /tickets`

Send JSON with `ticket_id` and `text`. No API key or sign-in is required. `text` must contain 1–2,000 characters, and extra JSON fields are rejected.

```http
POST /tickets
Content-Type: application/json

{"ticket_id":"LIVE-01","text":"Where is my order KRT-938487? Please track it."}
```

The response includes `request_id`, `intent`, `action`, `reply`, and `needs_human`. The same request ID is returned in the `X-Request-ID` header. The app validates the model's structured label, checks tool observations and company policy, and escalates when it cannot safely answer.

Run a request from any terminal:

```bash
curl -sS -i https://ticketsense-saurav.onrender.com/tickets \
  -H 'Content-Type: application/json' \
  -d '{"ticket_id":"LIVE-02","text":"Where is my order KRT-938487? Please track it."}'
```

Invalid input returns HTTP 422. If Groq is unavailable or its quota is exhausted, the service returns a safe `ESCALATE` response with `needs_human: true`; check the structured Render logs for the error class.

## Observed live verification

After the public deployment reached **Live** on 31 December 2026 (IST), the following checks were run against the public URL with no caller credential:

| Check | Observed result |
| --- | --- |
| `GET /healthz` | HTTP 200, `{"status":"ok"}` |
| `POST /tickets` without a client key | HTTP 200; `track_order` → `SHARE_STATUS`; no human handoff (public deployment) |
| `POST /tickets` missing `text` | HTTP 422, `text` reported as required |

The live ticket response was:

```json
{
  "request_id": "d0fbcaec",
  "intent": "track_order",
  "action": "SHARE_STATUS",
  "reply": "Your order KRT-938487 is currently placed and is expected to be shipped soon. The estimated delivery date is 2026-12-14.",
  "needs_human": false
}
```

The public test used ticket ID `PUBLIC-01` and returned `X-Request-ID: d0fbcaec`. This verifies one end-to-end live request without an external API key; it is not a new statistical evaluation of the model. The earlier authenticated test also returned a valid order response, before the caller-key requirement was removed.

## Capstone result and limits

The [Colab workbook](https://colab.research.google.com/drive/1-d6az06CmsXq8SaIZ-TDLQtYgESAhKEP) records four passes. The final Run all summary showed TEST intent accuracy **0.983**, agent action accuracy **27/32 = 0.844**, zero unverified facts sent, zero policy violations, and Task 12 tests **5/5**. Its per-1,000-ticket estimates were **$0.125 SMALL** and **$0.247 LARGE**. The Pass 4 TEST table reported 0.000 invalid rate for both models and LARGE accuracy 0.967; the earlier 0.433 invalid rate and $0.140 LARGE estimate belonged to rate-limited passes.

Pass 4's restarted usage counter showed **0 live SMALL calls / 0 tokens** (cached answers) and **25 live LARGE calls / 17,270 tokens**. Pass 3 separately recorded **99,285 SMALL + 85,374 LARGE = 184,659** live tokens. These counters describe different run contexts and must not be combined into one session total. The full pass-by-pass evidence is in [colab_results.md](colab_results.md).

This API is a portfolio demonstration. It has no persistent database, external order integration, customer identity verification, or production-grade rate limiting. Both health and ticket endpoints are public. Groq quotas can affect availability; keep the Groq credential only in Render.
