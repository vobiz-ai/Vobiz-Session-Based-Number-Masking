# Vobiz — Session-Based Two-Way Number Masking

**Connect a field agent and a customer through a *temporary* masking number that is assigned per job and recycled afterwards — using a small pool of [Vobiz](https://vobiz.ai) numbers and a FastAPI backend.**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-3776ab.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688.svg)](https://fastapi.tiangolo.com/)
[![Docs](https://img.shields.io/badge/Docs-docs.vobiz.ai-1f8b4c.svg)](https://docs.vobiz.ai)

> This is the **two-way, session-based** flavour of Vobiz number masking, one of
> four reference implementations built and maintained by the Vobiz team. See
> [Choosing a masking strategy](#choosing-a-masking-strategy) to compare all four
> and pick the right one.

---

## Overview

Number masking lets two people speak on a real phone call without either of them
learning the other's phone number. A platform-owned number — a DID — sits in the
middle. Whoever dials it reaches the platform, which places a second call to the
other party and bridges the two legs, presenting the masking number as the caller
ID so the real numbers never reach either handset.

This repository implements the flavour where the *job* is the address. Instead of
permanently assigning numbers to people, the backend keeps a small pool of DIDs
and lends one out for the duration of a session. Your application calls
`POST /create-session` with the two real numbers when a delivery, ride or
appointment begins; the backend picks a free number from the pool, binds it to
that pairing with an expiry, and hands the number back to you to show in your
app. While the session is live, either party dialling that number is bridged to
the other. When it expires or you terminate it, the number returns to the pool
for the next job.

That recycling is what makes the strategy scale. You size the pool to your **peak
concurrent conversations**, not to your number of customers or relationships, so
a handful of DIDs can serve a very large number of jobs over a day. It also gives
you privacy by default: the link self-destructs, so a customer who keeps the
number and rings it a week later reaches nothing rather than reaching the agent.

The session lifecycle runs here on your backend, built from documented Vobiz
primitives — an Application `answer_url` plus `<Dial>` XML — which means you own
the session model completely and can shape TTLs, extension rules and pool policy
to fit your business. Vobiz owns the DIDs, terminates the inbound call and
performs the bridging. By the end of the setup below you will have a Vobiz
Application created over the REST API, your pool numbers attached to it, a local
server exposed over an HTTPS tunnel, and a real call bridged through a session
you created moments earlier.

---

## Choosing a masking strategy

Four sibling repositories implement the same idea with different trade-offs. They
share the same `vobiz_xml.py` helpers and the same `setup_live.py` shape, so
moving between them is cheap. **This repository is the highlighted row.**

| Strategy | DIDs required | Who may call | State needed | Best for |
|----------|---------------|--------------|--------------|----------|
| **Session-based two-way (this repo)** | **A pool sized to peak concurrent conversations** | **Only the two numbers bound to the live session** | **Session store with a TTL** | **High volume, short-lived jobs — deliveries, rides, viewings** |
| [One-way (destination-based)](https://github.com/vobiz-ai/Vobiz-One-Way-Number-Masking) | One per destination | Anyone, from any phone | None — stateless lookup | A small, fixed set of protected people reachable by the general public |
| [Two-way (client-hosted)](https://github.com/vobiz-ai/Vobiz-Two-Way-Number-Masking) | Two per pairing — one per direction | Only the two registered real numbers | None — static table | Long-lived agent ↔ customer relationships where both sides must initiate |
| [PIN-based (single DID)](https://github.com/vobiz-ai/Vobiz-PIN-Based-Number-Masking) | Exactly one, for everybody | Anyone who knows a valid PIN, optionally allow-listed | None — PIN table | Many destinations reachable through one advertised number |

A quick way to choose: if the *job* is the address, use sessions. If the number
**is** the address, use one-way. If the *pair* is the address, use two-way. If
the *PIN* is the address, use PIN-based.

### Pros and cons of session-based masking

**Pros**
- Fewest numbers for two-way calling — a small pool serves everyone through
  reuse, sized to concurrency rather than to customer count.
- Privacy by default — the link self-destructs at expiry, so old numbers go cold.
- Minimal application work — your app calls create, optionally extend, then
  terminate.
- One masking number covers **both** directions of a pairing, unlike the
  two-number arrangement.

**Cons**
- Registered numbers only — both parties are identified by their real number.
- Extra API calls for session management on top of the call flow itself.
- Needs a durable store and a pool sized for concurrency before it is used in
  anger; the in-memory store here resets on restart.

---

## What you can build with it

- **Delivery and courier contact.** Bind the rider to the recipient for the
  length of the drop. Both can call each other; when the parcel is delivered you
  terminate the session and the number is free for the next one.
- **Ride-hailing.** A session per trip. The rider and driver reach each other on
  one number that stops working shortly after drop-off, so neither can call the
  other days later.
- **Property viewings.** A session per appointment. The applicant can ring the
  agent while they are trying to find the door, and not afterwards.
- **On-demand home services.** Plumber, cleaner or technician paired with a
  household for the visit window, with `extend-session` covering the job running
  long.
- **Temporary marketplace negotiations.** Buyer and seller talk for the duration
  of a deal without either handing over a number that outlives it.
- **Time-boxed support escalations.** Bind a customer to a named engineer for an
  incident window, then let the binding lapse automatically when it closes.

---

## How it works

There are two flows: a **session lifecycle** your application drives over JSON,
and a **call flow** Vobiz drives over form-encoded webhooks.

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

The direction is resolved without any per-direction configuration. A session
stores `fe` and `customer`; `Session.counterpart(caller)` compares the caller
against both and returns the other one. That is why a single masking number can
serve both directions here, where the static two-way flavour needs one number per
direction.

Number matching is deliberately forgiving. `sessions._norm()` strips everything
that is not a digit and keeps the **last ten digits**, so formatting differences
such as spaces, a leading zero or a missing country code are absorbed. The same
normalisation keys the pool index, so the masking number Vobiz reports as `To`
matches the number you handed out regardless of format.

Allocation is lazy rather than scheduled. `create()` calls `purge_expired()`
first, then walks `MASKING_POOL` in order and takes the first number that is
either unbound or bound to an expired session. If every number is in use it
raises, and `/create-session` answers `{"error": "no_free_masking_number"}` —
your application should treat that as back-pressure and either retry or grow the
pool.

Rejection is explicit rather than silent, and distinguishes the two failure
modes. An unknown or expired masking number gets
`<Hangup reason="session_expired"/>`; a live session dialled by somebody who is
neither party gets `<Hangup reason="not_in_session"/>`.

---

## Architecture

| File | Responsibility |
|------|----------------|
| `app.py` | FastAPI application. Three JSON session-lifecycle endpoints your app calls, the `POST /answer` webhook Vobiz calls, and `GET /health` returning `{"status": "ok", "strategy": "two-way-session"}`. Defines the `CreateSessionRequest` model. |
| `sessions.py` | The session engine. Loads `MASKING_POOL` and `SESSION_TTL_MINUTES` from the environment, defines the `Session` dataclass and `SessionStore`, and exposes the module-level singleton `store`. |
| `vobiz_xml.py` | Builders that emit Vobiz XML strings — `response()`, `dial()`, `speak()`, `hangup()`, `gather()` — with attribute quoting and text escaping handled via `xml.sax.saxutils`. |
| `setup_live.py` | One-time live provisioning. Creates a Vobiz Application pointing at `PUBLIC_BASE_URL/answer` and attaches it to every number in `MASKING_POOL`. |
| `test_flows.py` | Offline tests driving the app through `fastapi.testclient.TestClient` — creation, both directions, an outsider, an unknown number, and termination freeing the DID. No calls, no credentials, no network. |
| `.env.example` | Template for the six environment variables the code reads. Copy to `.env`, which is gitignored. |
| `GUIDE.md` | A long, beginner-friendly walkthrough of the same flow, including wire-level message examples and a glossary. |

### The `Session` model

| Field | Meaning |
|-------|---------|
| `session_id` | Opaque identifier, 16 hex characters from `secrets.token_hex(8)`. Used to extend or terminate. |
| `masking_number` | The pool DID lent to this session. |
| `fe` | The field agent's real number. |
| `customer` | The customer's real number. |
| `expires_at` | Timezone-aware UTC instant after which the session is dead. |

`SessionStore` keeps two indexes over the same objects: `_by_masking`, keyed on
the normalised masking number and used by the call flow, and `_by_id`, keyed on
the session id and used by the lifecycle endpoints.

### Where state lives

| Concern | Owner |
|---------|-------|
| Phone numbers (the pool DIDs) | Vobiz |
| `answer_url` routing (the Application object) | Vobiz |
| Session records, pool allocation and expiry | **Your backend** (`sessions.py`) |
| Direction resolution | **Your backend** (`Session.counterpart`) |
| Call bridging and media | Vobiz |

This is the one flavour of the four that is genuinely stateful. `SessionStore`
holds everything in two Python dictionaries inside a single process, which is
perfect for reading and testing and is the first thing to replace — see the
[Roadmap](#roadmap). Two consequences follow: sessions do not survive a restart,
and running more than one replica gives each replica its own private view of the
pool, so two replicas can lend the same DID to different pairings.

---

## Prerequisites

| Requirement | Notes |
|-------------|-------|
| A Vobiz account | Sign up at [vobiz.ai](https://vobiz.ai). You need your Auth ID and Auth Token from the [console](https://console.vobiz.ai). |
| At least two Vobiz DIDs | Voice-enabled numbers on your account. The pool size is your ceiling on concurrent masked conversations. |
| Two real phones | Both the agent number and the customer number ring for real when you test live, and both must be the numbers you passed to `create-session`. |
| Python 3.9 or newer | Every module uses `from __future__ import annotations`, so PEP 604 (`str \| None`) syntax is fine on 3.9. Developed against 3.11. |
| An HTTPS tunnel | [cloudflared](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/) or [ngrok](https://ngrok.com/), so Vobiz can reach a locally running server. Vobiz needs a publicly resolvable HTTPS URL. |
| `curl` (optional) | For creating sessions and poking the webhook by hand. |

You do **not** need a database, a message queue, or any cloud account beyond
Vobiz to run this example — though a durable store is the first thing you would
add for real use.

---

## Setup

1. **Clone the repository and enter it.**

   ```bash
   git clone https://github.com/vobiz-ai/Vobiz-Session-Based-Number-Masking.git
   cd Vobiz-Session-Based-Number-Masking
   ```

2. **Create a virtual environment and install the dependencies.**

   ```bash
   python -m venv .venv
   source .venv/bin/activate          # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   ```

3. **Install `httpx` if you intend to run the test suite.** `TestClient` needs
   it and it is not listed in `requirements.txt`.

   ```bash
   pip install httpx
   ```

4. **Create your `.env`.**

   ```bash
   cp .env.example .env
   ```

   Fill in `VOBIZ_AUTH_ID` and `VOBIZ_AUTH_TOKEN`, list your pool DIDs in
   `MASKING_POOL`, and set `SESSION_TTL_MINUTES` to suit your job length. Every
   variable is documented under [Configuration](#configuration).

5. **Confirm the session and routing logic before touching your live account.**

   ```bash
   pytest -q
   ```

6. **Start the server.**

   ```bash
   uvicorn app:app --reload --port 8002
   ```

   Note that `--reload` restarts the process on file changes and therefore wipes
   every live session; drop it once you start testing real calls.

7. **Expose it over HTTPS.** In a second terminal:

   ```bash
   cloudflared tunnel --url http://127.0.0.1:8002
   ```

   Copy the printed `https://….trycloudflare.com` URL into `.env` as
   `PUBLIC_BASE_URL`.

8. **Provision your live Vobiz account.** This creates an Application and
   attaches it to every pool number, so run it deliberately:

   ```bash
   ./.venv/bin/python setup_live.py
   ```

9. **Create a session and place a real call.**

   ```bash
   curl -s -X POST localhost:8002/create-session \
     -H 'content-type: application/json' \
     -d '{"fe":"918888800001","customer":"918888800002"}'
   ```

   Dial the `masking_number` it returns from either of the two phones. The other
   one rings, showing the masking number as the caller ID.

> A `trycloudflare.com` hostname is ephemeral. If the tunnel restarts and the URL
> changes, update `PUBLIC_BASE_URL` and re-run `setup_live.py`, or point the
> Application at a stable domain you control.

---

## Configuration

Everything is read from the environment. `python-dotenv` loads a local `.env`
automatically at import time, and `.env` is gitignored. No phone number or
credential is hardcoded in source.

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `VOBIZ_AUTH_ID` | Yes, for `setup_live.py` | none | Your Vobiz Auth ID, sent as the `X-Auth-ID` header and used in the account path of every REST call. `setup_live.py` reads it with `os.environ[...]` and raises `KeyError` if it is absent. Not read by `app.py`. |
| `VOBIZ_AUTH_TOKEN` | Yes, for `setup_live.py` | none | Your Vobiz Auth Token, sent as the `X-Auth-Token` header. Also mandatory in `setup_live.py`. Not read by `app.py`. |
| `VOBIZ_API_BASE` | No | `https://api.vobiz.ai/api/v1` | Base URL for the Vobiz REST API. Override only to target a different environment. |
| `PUBLIC_BASE_URL` | Yes, for `setup_live.py` | none | The public HTTPS origin of *this* backend. `setup_live.py` strips any trailing slash and registers `<PUBLIC_BASE_URL>/answer` as the Application's `answer_url` and `hangup_url`. Not read by `app.py`. |
| `MASKING_POOL` | Yes in practice | `919000000001,919000000002` | Comma-separated pool DIDs in E.164 without a leading `+`. Whitespace is trimmed and empty entries dropped. The pool size is the hard ceiling on concurrent sessions — N numbers means at most N live conversations. `setup_live.py` attaches the Application to every entry. |
| `SESSION_TTL_MINUTES` | No | `30` | Default session lifetime in minutes, parsed with `int()` at import time. Used both when `create-session` omits `ttl_minutes` and by `extend-session`, which always resets to this default rather than to the session's original TTL. A non-numeric value raises `ValueError` at startup. |
| `APP_NAME` | No | `vobiz_session_number_masking` | Name given to the Vobiz Application created by `setup_live.py`. Useful when you provision more than one environment against the same account. |

Notes on the defaults: the placeholder values let `uvicorn` start and `pytest`
pass with no `.env` at all, which is what makes the offline test loop possible.
They are not routable numbers — replace them before going live.

---

## Running it

Start the server:

```bash
uvicorn app:app --reload --port 8002
```

You should see uvicorn bind to `127.0.0.1:8002`. Confirm it is alive:

```bash
curl -s localhost:8002/health
# {"status":"ok","strategy":"two-way-session"}
```

Create a session. This endpoint takes **JSON**, unlike the webhook:

```bash
curl -s -X POST localhost:8002/create-session \
  -H 'content-type: application/json' \
  -d '{"fe":"918888800001","customer":"918888800002"}'
```

```json
{"session_id":"…16 hex chars…","masking_number":"919000000001","expires_at":"2026-01-01T12:30:00+00:00"}
```

Now simulate what Vobiz POSTs when the agent dials that number — note this
endpoint takes **form fields**, not JSON:

```bash
curl -s -X POST localhost:8002/answer -d "From=918888800001" -d "To=919000000001"
```

```xml
<?xml version="1.0" encoding="UTF-8"?>
<Response><Dial callerId="919000000001" timeout="30"><Number>918888800002</Number></Dial></Response>
```

The same number in the other direction reaches the agent, and a third party is
turned away:

```bash
curl -s -X POST localhost:8002/answer -d "From=918888800002" -d "To=919000000001"
# -> <Dial callerId="919000000001"><Number>918888800001</Number></Dial>

curl -s -X POST localhost:8002/answer -d "From=910000000000" -d "To=919000000001"
```

```xml
<?xml version="1.0" encoding="UTF-8"?>
<Response><Speak>Your number is not part of this session.</Speak><Hangup reason="not_in_session"/></Response>
```

Finish the job and watch the number go cold:

```bash
curl -s -X POST localhost:8002/terminate-session/<session_id>
# {"terminated":true}

curl -s -X POST localhost:8002/answer -d "From=918888800001" -d "To=919000000001"
```

```xml
<?xml version="1.0" encoding="UTF-8"?>
<Response><Speak>This masking session has expired or does not exist.</Speak><Hangup reason="session_expired"/></Response>
```

Run the offline suite, which covers creation, both directions, an outsider, an
unknown number and termination freeing the DID:

```bash
pytest -q
# 5 passed
```

When you run `setup_live.py`, expect a `201` from the create call, an `app_id`,
then one attach line per pool number:

```
[*] Creating application 'vobiz_session_number_masking' -> answer_url=https://….trycloudflare.com/answer
    CREATE -> 201 {"app_id": …}
[*] app_id = …
    ATTACH 919000000001 -> 200 …
    ATTACH 919000000002 -> 200 …
```

---

## Reference

### Session lifecycle endpoints (called by your application)

| Method | Path | Body | Response |
|--------|------|------|----------|
| `POST` | `/create-session` | JSON `{"fe": …, "customer": …, "ttl_minutes": …}` — `ttl_minutes` is optional and defaults to `SESSION_TTL_MINUTES` | `{"session_id", "masking_number", "expires_at"}`, or `{"error": "no_free_masking_number"}` when the pool is exhausted |
| `POST` | `/extend-session/{session_id}` | none | `{"session_id", "expires_at"}`, or `{"error": "not_found_or_expired"}`. Resets the expiry to now plus `SESSION_TTL_MINUTES`, not plus the session's original TTL. |
| `POST` | `/terminate-session/{session_id}` | none | `{"terminated": true}` if the session existed, `{"terminated": false}` otherwise |

All three return HTTP `200` even on the error paths — the outcome is in the body,
so check the `error` key rather than the status code.

### Call-control endpoints (called by Vobiz)

| Method | Path | Input | Response |
|--------|------|-------|----------|
| `POST` | `/answer` | Form fields `From`, `To` (both required), plus optional `CallUUID`, `Direction`, `CallStatus` | `application/xml` — a `<Response>` containing either `<Dial>` or `<Speak>` + `<Hangup>` |
| `GET` | `/health` | none | `{"status": "ok", "strategy": "two-way-session"}` |

`From` and `To` are declared with `Form(...)`, so a request missing either one
gets a `422` from FastAPI rather than reaching the handler.

### Vobiz XML elements used

| Element | Attributes used here | Purpose |
|---------|----------------------|---------|
| [`<Response>`](https://docs.vobiz.ai/xml/overview/how-it-works) | — | Root element of every reply. |
| [`<Dial>`](https://docs.vobiz.ai/xml/dial) | `callerId`, `timeout` | Places the B-leg and bridges it to the A-leg. `callerId` is the session's masking number, which is what both parties see. `timeout` is 30 seconds. |
| `<Number>` | — | Nested inside `<Dial>`; the counterpart's real number. |
| [`<Speak>`](https://docs.vobiz.ai/xml/speak) | — | Reads the two rejection messages to the caller. |
| [`<Hangup>`](https://docs.vobiz.ai/xml/hangup) | `reason` | Ends the call. This example uses `reason="session_expired"` and `reason="not_in_session"`. |

`vobiz_xml.py` also ships a [`<Gather>`](https://docs.vobiz.ai/xml/gather)
builder supporting `action`, `method`, `inputType`, `numDigits`, `finishOnKey`,
`executionTimeout` and `language`. This flavour does not use it — it is there
because the four masking examples share the same helper module.

### Vobiz REST calls made by `setup_live.py`

Both requests carry the headers `X-Auth-ID`, `X-Auth-Token` and
`Content-Type: application/json`, with a 20-second timeout.

| Call | Request | Body |
|------|---------|------|
| [Create Application](https://docs.vobiz.ai/applications) | `POST {VOBIZ_API_BASE}/Account/{auth_id}/Application/` | `app_name`, `answer_url`, `answer_method: POST`, `hangup_url`, `hangup_method: POST` |
| [Attach number](https://docs.vobiz.ai/applications) | `POST {VOBIZ_API_BASE}/Account/{auth_id}/numbers/{%2BDID}/application` | `{"application_id": …}` |

The DID in the attach path is URL-encoded with its `+` prefix — `919000000001`
becomes `%2B919000000001`.

---

## Troubleshooting

| Symptom | Likely cause | Fix |
|---------|--------------|-----|
| Caller hears "This masking session has expired or does not exist." | `get_active_by_masking()` found no live session for `To`. The session expired, was terminated, or the process restarted and wiped the in-memory store. | Create a fresh session. If it keeps happening during development, drop `--reload` from the uvicorn command — a file save restarts the process and loses every session. |
| Caller hears "Your number is not part of this session." | The session is live but `counterpart()` matched neither `fe` nor `customer`, so the caller is a third party. | Check the numbers you passed to `create-session` against the number the caller is actually dialling from. |
| `create-session` returns `{"error": "no_free_masking_number"}`. | Every number in `MASKING_POOL` is bound to a live session — the pool is the ceiling on concurrency. | Terminate finished sessions, shorten `SESSION_TTL_MINUTES`, or add more DIDs to `MASKING_POOL`. |
| Sessions vanish after a code change or a deploy. | `SessionStore` holds everything in process memory; a restart discards it. | Expected with the in-memory store. Replace it with a shared datastore — see the [Roadmap](#roadmap). |
| Two replicas hand out the same masking number to different pairings. | Each process has its own `SessionStore` and its own view of pool availability. | Run a single replica until the store is shared, or move the store to Redis or a database. |
| `extend-session` gives a shorter expiry than expected. | `extend()` always resets to now plus `SESSION_TTL_MINUTES`, ignoring any longer `ttl_minutes` the session was created with. | Pass the longer value through `SESSION_TTL_MINUTES`, or extend `sessions.py` to accept a per-call TTL. |
| `create-session` returns `422 Unprocessable Entity`. | The body was not JSON, or `fe` or `customer` was missing — this endpoint takes a JSON model, unlike `/answer`, which takes form fields. | Send `-H 'content-type: application/json'` with both keys present. |
| `pytest` aborts with `RuntimeError: The starlette.testclient module requires the httpx package to be installed.` | `requirements.txt` does not list `httpx`, which `fastapi.testclient.TestClient` needs. | `pip install httpx`, then re-run `pytest -q`. |
| The app fails at startup with `ValueError: invalid literal for int()`. | `SESSION_TTL_MINUTES` is not a plain integer — a stray comment, unit or quote in `.env`. | Set it to bare digits, for example `30`. |
| `setup_live.py` exits immediately with `KeyError: 'VOBIZ_AUTH_ID'`. | `load_dotenv()` reads `.env` relative to the working directory and found nothing, or the variable is missing from the file. | Run the script from the repository root and confirm `.env` exists with all three mandatory variables. |
| `CREATE -> 401` (or any non-`200`/`201`) and the script returns exit code 1. | Wrong Auth ID or Auth Token, or `VOBIZ_API_BASE` points somewhere unexpected. | Re-copy both credentials from the console; leave `VOBIZ_API_BASE` at its default unless you were told otherwise. |
| `ATTACH … -> 404`, or fewer attach lines than pool numbers. | A number is not on your account, or it was written with a `+` or spaces — `setup_live.py` prepends the `+` itself and drops empty entries. | Use bare E.164 digits with country code and no `+`, and confirm every pool DID is listed on your account. |
| Vobiz reports the answer URL is unreachable, or calls simply hang up. | The tunnel restarted and issued a new hostname, so the Application's `answer_url` points at a dead origin. | Update `PUBLIC_BASE_URL` and re-run `setup_live.py`, or move to a stable HTTPS domain. |

---

## Security notes

- **The session store is the sensitive asset.** Every live `Session` holds two
  real personal phone numbers *and* the fact that those two people are connected
  right now, which is often more sensitive than either number alone. When you
  replace the in-memory store, treat the datastore as a personal-data store:
  encrypt at rest, restrict access, and keep it out of debug dumps and heap
  snapshots.
- **If the store leaks, masking stops protecting anyone in it.** An attacker
  learns both sides of every live pairing and, if you retain history, of past
  ones too. Treat it as a personal-data breach: terminate every live session so
  the numbers go cold immediately, rotate the pool DIDs, and notify the people
  involved under whatever regime applies to you.
- **The lifecycle endpoints are unauthenticated in this example.** Anyone who can
  reach `/create-session` can burn your entire pool in a few requests and cause a
  denial of service, and anyone who can reach `/terminate-session/{id}` can cut
  a live conversation. Put these three endpoints behind authentication and keep
  them on a private network — they are for your application, never the public
  internet.
- **`/answer` is unauthenticated too.** Anyone who discovers the tunnel URL can
  POST to it and, by varying `From`, probe which real numbers are bound to a
  masking DID. Restrict it — an IP allow-list for Vobiz's egress, a shared secret
  in the path, mutual TLS, or a signature check — and serve it over HTTPS only.
- **Recycled numbers carry a real risk.** A DID returned to the pool is handed to
  a different pairing later. Anyone who kept the old number and rings it during
  the *next* session reaches a stranger's session rather than nothing. Keep TTLs
  short, terminate explicitly when a job ends, and consider a cool-down period
  before a number is lent out again.
- **Session ids should stay secret.** They are 16 hex characters from `secrets`,
  which is unguessable, but knowing one is enough to extend or terminate that
  session. Do not put them in URLs you log, in analytics, or in anything shared
  with the end user.
- **Caller ID is an identity claim, not proof.** `counterpart()` trusts the
  `From` value Vobiz reports. That is a reasonable trust boundary on a
  carrier-delivered call, but it is not authentication in the cryptographic
  sense; for higher assurance, combine it with a PIN or an app-initiated flow.
- **Minimise what you retain.** This example logs nothing and keeps no history:
  `purge_expired()` deletes session records outright. If you add persistence or
  logging, avoid writing real numbers in clear text, keep `CallUUID` for
  correlation, and set a retention window rather than accumulating a permanent
  record of who spoke to whom.
- **Credentials in `setup_live.py` are account-wide.** The Auth Token can create
  Applications and re-point numbers. Scope, store and rotate it accordingly, and
  never paste live values into an issue or a pull request.

---

## Roadmap

> Planned improvements to this example. Ideas and pull requests are welcome —
> open an issue to discuss anything here.

- [ ] Replace the in-memory `SessionStore` with a shared datastore such as Redis
      or Postgres, so sessions survive a restart and several replicas share one
      consistent view of the pool.
- [ ] Make pool allocation safe under concurrency. `create()` currently reads and
      writes plain dictionaries with no lock, so two simultaneous requests can be
      handed the same masking number.
- [ ] Add proper DID pool management: track allocation history, apply a cool-down
      before a number is recycled to a new pairing, and expose pool utilisation
      so you can tell when to buy more numbers.
- [ ] Authenticate the session lifecycle endpoints and the inbound webhook, and
      rate-limit `/create-session` so the pool cannot be exhausted by a caller
      who should not have reached it.
- [ ] Return meaningful HTTP status codes from the lifecycle endpoints — `404`
      for a missing session, `409` or `503` for an exhausted pool — instead of
      `200` with an `error` key.
- [ ] Purge expired sessions on a background schedule rather than only when
      `create()` happens to run, so a quiet period does not leave dead records
      holding pool entries in the index.
- [ ] Emit structured call records and metrics — masked-call volume, sessions
      created and expired, pool utilisation, rejection counts by reason — behind
      a `/metrics` endpoint.
- [ ] Broaden `test_flows.py` beyond the five existing cases to cover TTL expiry
      with a frozen clock, pool exhaustion, `extend-session`, and malformed
      configuration, and run it in CI on every push.
- [ ] Pin the test dependencies (`httpx`) in `requirements.txt` so a fresh clone
      can run `pytest` without an extra install step.

---

## Contributing

Issues and pull requests are welcome — bug reports, corrections to the docs, and
additional test coverage all help.

Before opening a pull request:

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt httpx
pytest -q
```

Please keep changes grounded in the Vobiz XML and REST behaviour documented at
[docs.vobiz.ai](https://docs.vobiz.ai), keep real phone numbers and credentials
out of commits, and describe how you verified a change — offline tests, a live
call, or both.

## License

Released under the [MIT License](./LICENSE) © Vobiz.

MIT is permissive: you may use, modify, and redistribute this code, including in
closed-source commercial products, provided the copyright notice and licence text
are retained. There is no warranty. If your organisation needs a different
licensing arrangement, contact [piyush@vobiz.ai](mailto:piyush@vobiz.ai).

## Built by Team Vobiz

[Vobiz](https://vobiz.ai) is a programmable voice and SIP-trunking platform for
voice APIs, SIP trunking, and AI voice agents. This repository is built and
maintained by the Vobiz team.

**Maintainer:** Piyush Sahoo — [piyush@vobiz.ai](mailto:piyush@vobiz.ai) · [LinkedIn](https://www.linkedin.com/in/piyush-s713/)

Questions, or want to talk through an integration? Open an issue on this repo,
or reach out directly at [piyush@vobiz.ai](mailto:piyush@vobiz.ai).

**Useful links:** [Docs](https://docs.vobiz.ai) · [API reference](https://docs.vobiz.ai/api-reference) · [Sign up](https://vobiz.ai)
