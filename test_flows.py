from fastapi.testclient import TestClient

import sessions
from app import app

client = TestClient(app)

FE = "919876511111"
CUSTOMER = "919876522222"


def _new_session():
    sessions.store = sessions.SessionStore()  # reset for isolation
    r = client.post("/create-session", json={"fe": FE, "customer": CUSTOMER})
    return r.json()


def test_create_session_returns_masking_number():
    data = _new_session()
    assert data["masking_number"] in sessions.MASKING_POOL
    assert data["session_id"]


def test_fe_and_customer_bridge_to_each_other():
    data = _new_session()
    m = data["masking_number"]

    r1 = client.post("/answer", data={"From": FE, "To": m})
    assert f"<Number>{CUSTOMER}</Number>" in r1.text
    assert f'callerId="{m}"' in r1.text

    r2 = client.post("/answer", data={"From": CUSTOMER, "To": m})
    assert f"<Number>{FE}</Number>" in r2.text


def test_outsider_rejected():
    data = _new_session()
    r = client.post("/answer", data={"From": "910000000000", "To": data["masking_number"]})
    assert "<Hangup" in r.text


def test_expired_or_unknown_session_rejected():
    _new_session()
    r = client.post("/answer", data={"From": FE, "To": "919999999999"})
    assert "<Hangup" in r.text


def test_terminate_session_frees_masking_number():
    data = _new_session()
    assert client.post(f"/terminate-session/{data['session_id']}").json()["terminated"]
    r = client.post("/answer", data={"From": FE, "To": data["masking_number"]})
    assert "<Hangup" in r.text
