# TicketSense API demo

Public FastAPI demo of the TicketSense capstone. Orders are deterministic mock records dated 2026-12-08; state is in memory and resets on restart. No customer data is connected.

## Run locally

Install `requirements.txt` in a virtual environment. Set `GROQ_API_KEY` in the environment (never in a source file), then run:

```bash
uvicorn main:app --host 0.0.0.0 --port 8000
```

`GET /healthz` reports readiness. `POST /tickets` accepts `{"ticket_id":"T-001","text":"Where is my order KRT-123456?"}`. `/docs` provides interactive API documentation. Set `TICKETSENSE_API_KEY` and send its value in the `X-API-Key` header to protect model quota. Without a Groq key, ticket requests safely escalate to a human. If a Groq key is present but the API access key is missing, ticket requests return 503 until access is configured.

## Render

Python web service; build `pip install -r requirements.txt`; start `uvicorn main:app --host 0.0.0.0 --port $PORT`; health check `/healthz`. Set a **fresh** `GROQ_API_KEY` and a separate random `TICKETSENSE_API_KEY` through Render's secret environment variables. Never use the key previously exposed in the original notebook. The health endpoint stays public; ticket requests require `X-API-Key` once configured.

The v2 few-shot examples were generated from the notebook's POOL split only. No TEST examples or dataset download are needed at API startup. Model quota exhaustion returns a safe escalation.
