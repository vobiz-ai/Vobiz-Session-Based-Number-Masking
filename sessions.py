"""In-memory dynamic-session store for two-way masking.

A session binds a single masking number (drawn from a small pool) to an
FE<->Customer pairing for a limited time. While the session is live, either
party can call the masking number any number of times and reach the other.

This models the PDF's "two-way mapping (session based, hosted by Vobiz)" flavour.
Vobiz does not expose a public number-masking-session API in its docs, so the
session lifecycle is implemented here on the client backend using documented
primitives (answer_url + Dial XML). Swap this store for Redis/DB in production.
"""
from __future__ import annotations

import os
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv

load_dotenv()

# How long a session lives before auto-expiring (minutes).
DEFAULT_TTL_MINUTES = int(os.environ.get("SESSION_TTL_MINUTES", "30"))

# Pool of masking numbers the backend can hand out (E.164, no '+'), from .env as
# a comma-separated list. N numbers => N concurrent conversations. Replace the
# defaults with your own Vobiz DIDs in .env.
MASKING_POOL = [
    n.strip()
    for n in os.environ.get("MASKING_POOL", "919000000001,919000000002").split(",")
    if n.strip()
]


def _norm(number: str) -> str:
    """Normalise a phone number for comparison: digits only, last 10 digits.
    Tolerant of '+', spaces, leading 0, and a missing country code."""
    digits = "".join(c for c in (number or "") if c.isdigit())
    return digits[-10:] if len(digits) >= 10 else digits


@dataclass
class Session:
    session_id: str
    masking_number: str
    fe: str
    customer: str
    expires_at: datetime

    def is_expired(self, now: datetime | None = None) -> bool:
        now = now or datetime.now(timezone.utc)
        return now >= self.expires_at

    def counterpart(self, caller: str) -> str | None:
        """Given the caller's real number, return the other party to dial.
        Matching is tolerant of phone-number formatting (see `_norm`)."""
        c = _norm(caller)
        if c == _norm(self.fe):
            return self.customer
        if c == _norm(self.customer):
            return self.fe
        return None


class SessionStore:
    def __init__(self) -> None:
        self._by_masking: dict[str, Session] = {}
        self._by_id: dict[str, Session] = {}

    def _free_masking_number(self) -> str | None:
        for number in MASKING_POOL:
            existing = self._by_masking.get(_norm(number))
            if existing is None or existing.is_expired():
                return number
        return None

    def create(self, fe: str, customer: str, ttl_minutes: int = DEFAULT_TTL_MINUTES) -> Session:
        self.purge_expired()
        masking = self._free_masking_number()
        if masking is None:
            raise RuntimeError("no free masking number in pool")
        session = Session(
            session_id=secrets.token_hex(8),
            masking_number=masking,
            fe=fe,
            customer=customer,
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=ttl_minutes),
        )
        self._by_masking[_norm(masking)] = session
        self._by_id[session.session_id] = session
        return session

    def get_active_by_masking(self, masking_number: str) -> Session | None:
        session = self._by_masking.get(_norm(masking_number))
        if session is None or session.is_expired():
            return None
        return session

    def extend(self, session_id: str, ttl_minutes: int = DEFAULT_TTL_MINUTES) -> Session | None:
        session = self._by_id.get(session_id)
        if session is None or session.is_expired():
            return None
        session.expires_at = datetime.now(timezone.utc) + timedelta(minutes=ttl_minutes)
        return session

    def terminate(self, session_id: str) -> bool:
        session = self._by_id.pop(session_id, None)
        if session is None:
            return False
        self._by_masking.pop(_norm(session.masking_number), None)
        return True

    def purge_expired(self) -> None:
        for number, session in list(self._by_masking.items()):
            if session.is_expired():
                self._by_masking.pop(number, None)
                self._by_id.pop(session.session_id, None)


store = SessionStore()
