# Strategy 2 — Two-Way Masking with Dynamic Sessions: The Complete Beginner Guide

> If you have not read Strategy 1's guide yet, read it first. This one builds on
> the same ideas (masking number, Answer URL, `<Dial>`, bridging) and only adds
> **one new idea: the session**. We explain that new idea very slowly.

---

## Table of contents

1. [The one new idea: a "session"](#1-the-one-new-idea-a-session)
2. [Why sessions are better than fixed mappings](#2-why-sessions-are-better)
3. [The cast of characters and numbers](#3-the-cast-and-numbers)
4. [How many phone numbers do you need?](#4-how-many-numbers-do-you-need)
5. [The three moments in a session's life](#5-the-three-moments-in-a-sessions-life)
6. [The full end-to-end story](#6-the-full-end-to-end-story)
7. [Pictures of the whole flow](#7-pictures-of-the-whole-flow)
8. [The exact messages on the wire](#8-the-exact-messages-on-the-wire)
9. [The code, line by line](#9-the-code-line-by-line)
10. [How to run it](#10-how-to-run-it)
11. [Connecting to your real Vobiz number](#11-connecting-to-your-real-vobiz-number)
12. [Testing without real calls](#12-testing-without-real-calls)
13. [What can go wrong](#13-what-can-go-wrong)
14. [Pros, cons, and when to choose this](#14-pros-cons-and-when-to-choose-this)
15. [FAQ](#15-faq)
16. [Glossary](#16-glossary)

---

## 1. The one new idea: a "session"

In Strategy 1, the mapping was **permanent**: M1 always means "agent → customer",
forever, until you edit the file. That is fine for a fixed pair, but real life is
busy: today agent Asha delivers to customer Bharat; tomorrow Asha delivers to a
*different* customer; the same masking number should be reusable.

A **session** is a **temporary** mapping that is created on demand and then
expires by itself. Think of it like a **hotel room key card**:

- When you check in, the front desk **creates a key** that opens **your** room.
- The key works for **a limited time** (your stay).
- When you check out (or time runs out), the key **stops working**.
- The same physical card can be reused for the next guest after that.

A masking session is exactly that, but for a phone number:

- When a delivery starts, your backend **creates a session** that ties one
  masking number to *this* agent and *this* customer.
- The session works for **a limited time** (say 30 minutes).
- When it expires (or you end it), the masking number stops connecting them.
- The same masking number can then be **reused** for the next delivery.

So the masking number is no longer permanently glued to one pair. It is handed
out, used, and recycled — like hotel key cards or like Uber's "your driver" chat
that disappears after the trip.

---

## 2. Why sessions are better

| Fixed mapping (Strategy 1) | Dynamic session (Strategy 2) |
|----------------------------|-------------------------------|
| One masking number tied to one pair forever | Numbers handed out per delivery, then recycled |
| You manually edit the table | The system creates/destroys mappings automatically |
| Needs many numbers if many pairs at once | A small **pool** of numbers serves everyone, in turns |
| Mapping lives forever (privacy risk) | Mapping disappears at expiry (privacy by default) |

The big wins are **automatic privacy** (the link self-destructs) and **number
reuse** (you do not need one number per pair forever — you need only as many
numbers as the number of calls happening *at the same time*).

> In the PDF this flavour is called **"two-way mapping, session based, hosted by
> Vobiz"**. Vobiz does not currently expose a public "create masking session"
> API in its docs, so in this example the session logic lives on **your backend**
> using the same building blocks (Answer URL + `<Dial>`). The behaviour is
> identical; only the place where the session lives differs. When Vobiz ships a
> native session API, you would swap our in-memory store for their API calls.

---

## 3. The cast and numbers

Same actors as before:

```
Agent (FE) real number ........ +91 98765 11111   (in code: 919876511111)
Customer real number .......... +91 98765 22222   (in code: 919876522222)
```

But the masking number is **not fixed** now. Instead we keep a small **pool** of
numbers the system can hand out:

```
Masking pool (numbers the system can lend out, one at a time):
  +91 80 4000 1234   (in code: 918040001234)
  +91 80 4000 1235   (in code: 918040001235)
  +91 80 4000 1236   (in code: 918040001236)
```

When a session starts, the system picks a **free** number from this pool and
lends it to the agent↔customer pair until the session ends.

> Your real Vobiz number `+91 90000 00001` could be one of the numbers in this
> pool. To run more than one masking call **at the same time**, you would want
> more than one number in the pool. For a single live test, one number in the
> pool is enough.

---

## 4. How many numbers do you need?

This is the beautiful part. You do **not** need one number per pair. You need:

> **As many numbers as the maximum number of masked conversations happening at
> the same time (your "peak concurrency").**

Example: if at most 3 deliveries are ever on a masked call simultaneously, a
pool of 3 numbers is enough — even if you have 10,000 deliveries per day. The
numbers are borrowed and returned, like library books. As long as you have enough
books for everyone reading *right now*, you are fine; the rest of the day they get
returned and re-lent.

This is why the session approach needs **far fewer numbers** than one-way mapping
(Strategy 3), and is the most scalable two-way option.

---

## 5. The three moments in a session's life

A session has exactly three important moments. Learn these three verbs:

1. **Create** — "Start a temporary link between this agent and this customer, and
   give me a masking number to show them." This happens when a delivery begins.
2. **Use** — While the session is alive, either party dials the masking number and
   gets connected to the other. This can happen many times.
3. **End** — Either it **expires** by itself (time runs out) or you **terminate**
   it on purpose (delivery completed). After this, the masking number no longer
   connects them and goes back into the pool.

There is also an optional fourth verb, **Extend** — "the delivery is taking
longer, keep the link alive for another 30 minutes."

---

## 6. The full end-to-end story

### Step 0 — A delivery is assigned

Your delivery system decides: agent Asha (`919876511111`) will deliver to customer
Bharat (`919876522222`). It is time to let them talk safely.

### Step 1 — Create the session

Your delivery backend calls **your masking service**:

> "Please create a masking session for FE `919876511111` and Customer
> `919876522222`."

Your masking service:
- picks a free number from the pool, say `918040001234`,
- writes down: "918040001234 → {fe: 919...111, customer: 919...222, expires in 30
  minutes}",
- replies: "Done. The masking number is `918040001234`. Session id `a1b2c3`.
  Expires at 4:30 PM."

### Step 2 — Tell both people the number

Your app shows the agent a Call button (it will dial `918040001234`). It also
sends the customer an SMS/WhatsApp: "To contact your delivery agent, call
`+91 80 4000 1234`."

### Step 3 — Someone calls (the "Use" moment)

Say the agent taps Call. Their phone dials `918040001234`. The call reaches Vobiz.
Vobiz asks **your Answer URL**: "someone (`919876511111`) dialled `918040001234`,
what do I do?"

Your service looks up the **active session** for `918040001234`. It finds the live
session and asks: "who is calling? It's the agent. So the *other* party is the
customer." It replies with:

```xml
<Response><Dial callerId="918040001234"><Number>919876522222</Number></Dial></Response>
```

Vobiz calls the customer, shows `918040001234` as caller ID, and bridges. They
talk. If later the customer calls `918040001234`, the same logic runs in reverse:
caller is the customer, so connect to the agent.

### Step 4 — The session ends

When the delivery is done, your backend calls "terminate session `a1b2c3`", or it
simply expires after 30 minutes. Either way, the number `918040001234` returns to
the pool, and dialling it no longer connects anyone. The link has self-destructed.

---

## 7. Pictures of the whole flow

```
DELIVERY STARTS
   |
   |  (1) your backend: "create session(fe, customer)"
   v
MASKING SERVICE  --picks free pool number 918040001234, sets 30-min expiry-->
   |  returns { masking_number: 918040001234, session_id: a1b2c3, expires_at }
   v
APP shows Call button to agent;  SMS sends 918040001234 to customer
   |
   |  (3) agent dials 918040001234
   v
VOBIZ  --POST /answer  From=agent To=918040001234-->  MASKING SERVICE
   |                                                     |
   |                                   look up active session for 918040001234
   |                                   caller is agent -> other party = customer
   |   <Dial callerId=918040001234><Number>customer</Number></Dial>
   |<----------------------------------------------------|
   |  call customer AS 918040001234, then BRIDGE
   v
   agent <-> 918040001234 <-> customer   (talking)
   |
   |  (4) delivery done -> terminate session  (or 30 min passes -> expire)
   v
918040001234 returns to the pool, ready for the next delivery
```

---

## 8. The exact messages on the wire

### A) Create a session (your app → your masking service)

This is a normal JSON request **your own systems** make. Vobiz is not involved
yet.

Request:
```
POST /create-session
Content-Type: application/json

{ "fe": "919876511111", "customer": "919876522222", "ttl_minutes": 30 }
```

Response:
```json
{
  "session_id": "9f3a...",
  "masking_number": "918040001234",
  "expires_at": "2026-06-11T16:30:00+00:00"
}
```

`ttl_minutes` means "time to live in minutes" — how long before it auto-expires.

### B) Use the session (Vobiz → your Answer URL)

Exactly like Strategy 1: a form POST with `From`, `To`, `CallUUID`, etc. Your
reply is the `<Dial>` XML (shown above), or a hangup if the session is expired or
the caller isn't part of it:

```xml
<Response>
  <Speak>This masking session has expired or does not exist.</Speak>
  <Hangup reason="session_expired"/>
</Response>
```

### C) Extend / Terminate (your app → your masking service)

```
POST /extend-session/9f3a...      -> { session_id, expires_at: (new later time) }
POST /terminate-session/9f3a...   -> { terminated: true }
```

---

## 9. The code, line by line

Two files: `sessions.py` (the session store — the "front desk") and `app.py` (the
web server).

### `sessions.py`

```python
DEFAULT_TTL_MINUTES = 30
MASKING_POOL = ["918040001234", "918040001235", "918040001236"]
```

The default lifespan of a session, and the pool of numbers we can lend out.

```python
@dataclass
class Session:
    session_id: str
    masking_number: str
    fe: str
    customer: str
    expires_at: datetime
```

One session = which number is lent, to which agent and customer, and when it dies.

```python
    def is_expired(self, now=None):
        now = now or datetime.now(timezone.utc)
        return now >= self.expires_at
```

Has the key card stopped working? Compare "now" with the expiry time.

```python
    def counterpart(self, caller):
        if caller == self.fe:       return self.customer
        if caller == self.customer: return self.fe
        return None
```

Given who is calling, return the **other** person. If the caller is neither the
agent nor the customer, return `None` (a stranger — reject).

```python
    def create(self, fe, customer, ttl_minutes=DEFAULT_TTL_MINUTES):
        self.purge_expired()
        masking = self._free_masking_number()   # find a number not currently in use
        ...
        session = Session(session_id=secrets.token_hex(8), masking_number=masking,
                          fe=fe, customer=customer,
                          expires_at=now + timedelta(minutes=ttl_minutes))
```

To create: first clean out dead sessions, then grab a free number from the pool,
then make a new Session with a random id and an expiry 30 minutes from now.

```python
    def get_active_by_masking(self, masking_number):
        session = self._by_masking.get(masking_number)
        if session is None or session.is_expired():
            return None
        return session
```

When a call comes in for a masking number, find its **live** session (or `None`
if there isn't one / it expired).

`extend`, `terminate`, and `purge_expired` do exactly what their names say:
push the expiry later, delete a session, and sweep out expired ones.

### `app.py`

```python
@app.post("/create-session")
async def create_session(req: CreateSessionRequest):
    s = sessions.store.create(req.fe, req.customer, req.ttl_minutes)
    return {"session_id": s.session_id, "masking_number": s.masking_number,
            "expires_at": s.expires_at.isoformat()}
```

The "check-in desk": your app posts the agent + customer, gets back a masking
number and a session id.

```python
@app.post("/answer")
async def answer(From=Form(...), To=Form(...), ...):
    session = sessions.store.get_active_by_masking(To)
    if session is None:
        return Response(response(speak("...expired..."), hangup()), media_type=XML)

    destination = session.counterpart(From)
    if destination is None:
        return Response(response(speak("...not in this session..."), hangup()), media_type=XML)

    return Response(response(dial(destination, caller_id=session.masking_number, timeout=30)),
                    media_type=XML)
```

The Answer URL (what Vobiz calls): find the live session for the dialled number;
if none, hang up; figure out the other party; if the caller is a stranger, hang
up; otherwise dial the other party showing the masking number, and bridge.

```python
@app.post("/extend-session/{session_id}")     # push expiry later
@app.post("/terminate-session/{session_id}")  # end now, return number to pool
```

The session lifecycle controls. Simple.

---

## 10. How to run it

```bash
cd "number-masking-python"
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cd 2_two_way_vobiz_session
uvicorn app:app --reload --port 8002
```

---

## 11. Connecting to your real Vobiz number

1. Put your real number `919000000001` into the `MASKING_POOL` list in
   `sessions.py` (you can keep the others too once you own them).
2. Start the server, then in a second terminal: `ngrok http 8002`.
3. In the Vobiz dashboard, set the Answer URL of `+91 90000 00001` to
   `https://<your-ngrok>.ngrok-free.app/answer` (POST).
4. Create a session by POSTing to `/create-session` (see below), then dial the
   number it returns.

With a **single** number in the pool, you can run **one** masked call at a time —
perfect for a demo. For real traffic, add more numbers so several calls can run at
once.

---

## 12. Testing without real calls

```bash
# 1) create a session
python - <<'PY'
import requests
r = requests.post("http://localhost:8002/create-session",
                  json={"fe":"919876511111","customer":"919876522222"})
print(r.json())   # note the masking_number it returns
PY
```

Take the `masking_number` from the response and pretend each party dials it:

```bash
python - <<'PY'
import requests
M = "918040001234"  # use the masking_number you got above
print(requests.post("http://localhost:8002/answer",
      data={"From":"919876511111","To":M}).text)   # agent -> customer
print(requests.post("http://localhost:8002/answer",
      data={"From":"919876522222","To":M}).text)   # customer -> agent
PY
```

Automated tests cover create, both directions, stranger rejection, expiry, and
terminate:

```bash
pytest -q
```

---

## 13. What can go wrong

| Symptom | Cause | Fix |
|---------|-------|-----|
| `no_free_masking_number` | All pool numbers are busy | Add more numbers to `MASKING_POOL` |
| Call says "session expired" | TTL passed, or you never created a session | Create a session first; consider `extend` |
| Stranger gets through | You didn't check `counterpart()` | Keep the stranger check (returns `None`) |
| After restart, all sessions gone | Store is in-memory | Use Redis/DB for persistence in production |
| Two calls collide on one number | Pool too small for your concurrency | Size the pool to peak simultaneous calls |

---

## 14. Pros, cons, and when to choose this

**Pros**
- **Fewest numbers for two-way calling** — a small pool serves everyone via reuse.
- **Privacy by default** — the link self-destructs at expiry.
- **Minimal app work** — your app just calls create/terminate; the service does
  the rest.

**Cons**
- **Registered numbers only** — like Strategy 1, we identify parties by their real
  number, so they must call from known phones.
- **Extra API calls** — you must create (and ideally terminate) sessions.
- **You need a real store** — in production, sessions must survive restarts
  (Redis/DB), and the pool must be sized for concurrency.

**Choose this when:** you have many agent↔customer pairs over time, want strong
privacy, and want to keep your number count (and cost) low.

---

## 15. FAQ

**Q: How is this different from Strategy 1?**
A: Strategy 1's mapping is permanent and manual. Strategy 2 creates temporary
mappings automatically and recycles numbers. Same call flow, smarter lifecycle.

**Q: What if a delivery runs long?**
A: Call `/extend-session/{id}` to push the expiry later, or create with a longer
`ttl_minutes`.

**Q: What if the same number is needed by two pairs at once?**
A: It can't be — a number is only lent to one live session at a time. If the pool
is empty, `create` fails; add more numbers.

**Q: Do I lose sessions if the server restarts?**
A: With the in-memory store, yes. Swap it for Redis/Postgres in production.

**Q: Why is this called "hosted by Vobiz" in the PDF if the code is on my server?**
A: The PDF imagines Vobiz offering a native session API. Vobiz doesn't expose one
publicly yet, so we implement the identical behaviour on your backend with
documented primitives. If/when Vobiz ships the API, swap the store for their
calls — nothing else changes.

---

## 16. Glossary

- **Session:** a temporary masking link between two people, with an expiry.
- **TTL (time to live):** how long the session lasts before auto-expiring.
- **Pool:** the set of masking numbers available to lend out.
- **Concurrency / peak concurrency:** how many masked calls happen at the same
  time; this decides how many numbers you need.
- **Create / Use / Extend / Terminate:** the four moments of a session's life.
- **Counterpart:** given the caller, the other party in the session.
- **In-memory store:** data kept in RAM; lost on restart (fine for demos).
- (All Strategy-1 terms — Answer URL, `<Dial>`, bridge, E.164, ngrok, idempotent
  — still apply; see Strategy 1's glossary.)
