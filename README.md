# Vobiz — Session-Based Two-Way Number Masking

**Connect a field agent and a customer through a *temporary* masking number that
is assigned per delivery and recycled afterwards — using a small pool of
[Vobiz](https://vobiz.ai) numbers and a FastAPI backend.**

A masking number is bound to one FE↔Customer pairing for a limited time (default
30 min). While the session is live, either party dialling that number is bridged
to the other. When it expires (or you terminate it), the number returns to the
pool for the next delivery. Privacy is automatic — the link self-destructs.

> Built and maintained by **Team Vobiz**. This is the "two-way, session-based"
> flavour of Vobiz number masking.

---

## How it works

```
delivery starts ─► POST /create-session {fe, customer}
                     └─► backend picks a free pool number + sets expiry
                         returns { session_id, masking_number, expires_at }

either party dials the masking number
   └─► Vobiz POST /answer {From, To}
         └─► backend finds the live session for To, picks the OTHER party
             returns <Dial callerId=masking><Number>counterpart</Number></Dial>
         └─► Vobiz bridges the two legs

delivery done ─► POST /terminate-session/{id}  (or it auto-expires)
                 └─► masking number returns to the pool
```

**Endpoints**
- `POST /create-session` `{fe, customer, ttl_minutes?}` → `{session_id, masking_number, expires_at}`
- `POST /extend-session/{id}` · `POST /terminate-session/{id}`
- `POST /answer` — called by Vobiz; resolves direction from the live session + caller
- `GET /health`

> You need **as many numbers as your peak simultaneous masked calls**, not one per
> pair — numbers are borrowed and returned like library books.

> Vobiz has no public "masking session" API in its docs, so the session lifecycle
> runs here on the backend using documented primitives (answer_url + Dial XML).
> The in-memory store should be Redis/DB in production.

---

## Configuration (everything via `.env`)

```bash
cp .env.example .env
```

```ini
VOBIZ_AUTH_ID=MA_XXXXXXXXXXXXXXXX
VOBIZ_AUTH_TOKEN=your_auth_token
VOBIZ_API_BASE=https://api.vobiz.ai/api/v1
PUBLIC_BASE_URL=https://your-tunnel.trycloudflare.com

# Pool of masking DIDs (comma-separated, E.164). N numbers => N concurrent calls.
MASKING_POOL=919000000001,919000000002
SESSION_TTL_MINUTES=30
```

`.env` is gitignored; placeholder defaults let the app and tests run without one.

---

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app:app --reload --port 8002
```

### Test offline

```bash
pytest -q
# create a session, then simulate both parties dialling the number it returns:
curl -s -X POST localhost:8002/create-session -H 'content-type: application/json' \
  -d '{"fe":"918888800001","customer":"918888800002"}'
```

### Go live

```bash
uvicorn app:app --port 8002
cloudflared tunnel --url http://127.0.0.1:8002    # put URL in .env as PUBLIC_BASE_URL
./.venv/bin/python setup_live.py                  # create app + attach pool numbers
```

`setup_live.py` calls **Create Application** (`POST /Account/{auth_id}/Application/`)
and **Attach** (`POST /Account/{auth_id}/numbers/%2B<DID>/application`) for every
pool number.

---

## Project structure

| File | Purpose |
|------|---------|
| `app.py` | FastAPI: session lifecycle endpoints + `/answer` webhook. |
| `sessions.py` | In-memory session store; pool + TTL loaded from `.env`. |
| `vobiz_xml.py` | Vobiz XML builders. |
| `setup_live.py` | Create Application + attach pool numbers. |
| `test_flows.py` | Offline tests: create, both directions, stranger/expiry/terminate. |
| `GUIDE.md` | Beginner-friendly deep dive. |

---

## Architecture

- **Vobiz** owns the numbers, terminates the call, and bridges the legs; it asks
  your backend on every call.
- **Your backend** owns the session store and the direction logic, and is the
  only place that knows real numbers.
- A masking number is lent to exactly one live session at a time; size the pool
  to your peak concurrency.

For production: replace the in-memory store with Redis/DB, persist across
restarts, verify requests come from Vobiz, and use a stable HTTPS domain.

---

## Pros & cons

**Pros**
- Fewest numbers for two-way calling — a small pool serves everyone via reuse.
- Privacy by default — the link self-destructs at expiry.
- Minimal app work — your app just calls create/terminate.

**Cons**
- Registered numbers only (parties identified by their real number).
- Extra API calls for session management.
- Needs a real store + pool sized for concurrency in production.

---

## Built by Team Vobiz

[Vobiz](https://vobiz.ai) is a programmable voice & SIP-trunking platform.

**Maintainer:** Piyush Sahoo — [piyush@vobiz.ai](mailto:piyush@vobiz.ai) · [LinkedIn](https://www.linkedin.com/in/piyush-s713/)

Questions, or want to talk through an integration? Open an issue on this repo, or reach out directly at [piyush@vobiz.ai](mailto:piyush@vobiz.ai).

**Useful links:** [Docs](https://docs.vobiz.ai) · [API reference](https://docs.vobiz.ai/api-reference) · [Sign up](https://vobiz.ai)

## License

[MIT](./LICENSE) © Vobiz
