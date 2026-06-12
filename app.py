"""Strategy 2 — Two-way mapping (session based).

Your app asks the backend to start a masking session for an FE<->Customer pair.
The backend assigns a masking number from a pool with an expiry and returns it.
While live, either party dialling that number is bridged to the other. The
`/answer` webhook resolves the direction from the active session + caller.

Run:  uvicorn app:app --reload --port 8002
"""
from __future__ import annotations

from fastapi import FastAPI, Form, Response
from pydantic import BaseModel

import sessions
from vobiz_xml import dial, hangup, response, speak

app = FastAPI(title="Vobiz masking — two-way (session based)")

XML = "application/xml"


class CreateSessionRequest(BaseModel):
    fe: str
    customer: str
    ttl_minutes: int = sessions.DEFAULT_TTL_MINUTES


# --- Session lifecycle (called by your app/back-end, not by Vobiz) -----------

@app.post("/create-session")
async def create_session(req: CreateSessionRequest) -> dict:
    try:
        s = sessions.store.create(req.fe, req.customer, req.ttl_minutes)
    except RuntimeError:
        return {"error": "no_free_masking_number"}
    return {
        "session_id": s.session_id,
        "masking_number": s.masking_number,
        "expires_at": s.expires_at.isoformat(),
    }


@app.post("/extend-session/{session_id}")
async def extend_session(session_id: str) -> dict:
    s = sessions.store.extend(session_id)
    if s is None:
        return {"error": "not_found_or_expired"}
    return {"session_id": s.session_id, "expires_at": s.expires_at.isoformat()}


@app.post("/terminate-session/{session_id}")
async def terminate_session(session_id: str) -> dict:
    return {"terminated": sessions.store.terminate(session_id)}


# --- Call control (called by Vobiz) ------------------------------------------

@app.post("/answer")
async def answer(
    From: str = Form(...),
    To: str = Form(...),
    CallUUID: str = Form(default=""),
    Direction: str = Form(default=""),
    CallStatus: str = Form(default=""),
) -> Response:
    session = sessions.store.get_active_by_masking(To)
    if session is None:
        xml = response(
            speak("This masking session has expired or does not exist."),
            hangup(reason="session_expired"),
        )
        return Response(content=xml, media_type=XML)

    destination = session.counterpart(From)
    if destination is None:
        xml = response(
            speak("Your number is not part of this session."),
            hangup(reason="not_in_session"),
        )
        return Response(content=xml, media_type=XML)

    xml = response(dial(destination, caller_id=session.masking_number, timeout=30))
    return Response(content=xml, media_type=XML)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "strategy": "two-way-session"}
