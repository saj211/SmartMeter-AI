import math
import os
import tempfile

import pytest

os.environ["SMARTMETER_DB"] = os.path.join(tempfile.mkdtemp(), "t.db")

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app import ai, auth, billid, db
from app.config import SUPPLY_COST, bill_amount, pattern_for
from app.main import app, subs

A, B = subs.index[0], subs.index[1]


def client(name, role="customer", meter=None):
    c = TestClient(app)
    uid = auth.create_user(name, "password-123", role)
    assert c.post("/api/auth/login", json={"username": name, "password": "password-123"}).status_code == 200
    if meter:
        r = c.post("/api/me/meters", json={"bill_id": meter, "code": auth.activation_code(meter)})
        assert r.status_code == 200, r.text
    return c


@pytest.fixture(scope="module")
def users():
    return client("alice", meter=A), client("bob", meter=B), client("boss", "admin")


def test_bill_id_check_digit():
    bid = billid.make(12345678, 101)
    assert billid.parse(bid)["company"] == "101"
    with pytest.raises(ValueError):
        billid.parse(bid[:-1] + str((int(bid[-1]) + 1) % 10))


def test_tariff():
    assert pattern_for("normal", 1) == 200 and pattern_for("normal", 4) == 300
    values = [bill_amount(k, 200) for k in range(0, 900, 10)]
    assert values == sorted(values)


@pytest.mark.parametrize("kwh", [50, 150, 190, 250, 600])
def test_reward_cap(kwh):
    base = kwh * 1.2
    net = SUPPLY_COST * (base - kwh) - (bill_amount(base, 200) - bill_amount(kwh, 200))
    assert ai.reward(kwh, base, 200)["reward"] <= max(0, ai.SHARE * net) + 1
    assert ai.reward(kwh, math.nan, 200)["reward"] == 0


def test_login_required_and_password_hashed(users):
    assert TestClient(app).get(f"/api/meters/{A}/dashboard").status_code == 401
    with db.connect() as c:
        assert "password-123" not in c.execute("SELECT password FROM users").fetchone()[0]


def test_roles_and_ownership(users):
    alice, bob, boss = users
    assert alice.get(f"/api/meters/{A}/dashboard").status_code == 200
    for path in ("dashboard", "analytics", "invoices", "payments", "live", "service"):
        assert bob.get(f"/api/meters/{A}/{path}").status_code == 404, path
    assert alice.get("/api/admin/overview").status_code == 403
    assert boss.get("/api/admin/overview").status_code == 200
    assert boss.get("/api/admin/subscribers").json()["total"] == len(subs)


def test_claim_needs_code_and_free_meter(users):
    alice, bob, _ = users
    assert bob.post("/api/me/meters", json={"bill_id": A, "code": "wrong"}).status_code == 400
    assert bob.post("/api/me/meters", json={"bill_id": A, "code": auth.activation_code(A)}).status_code == 409


def test_cross_origin_blocked(users):
    r = users[0].post("/api/auth/logout", headers={"Origin": "http://evil.example"})
    assert r.status_code == 403


def test_billing_and_pdf(users):
    alice, bob, _ = users
    inv = alice.get(f"/api/meters/{A}/invoices").json()
    assert len(inv) == 12 and all(i["payable"] == i["amount"] - i["reward"] >= 0 for i in inv)
    iid = inv[0]["id"]
    pdf = alice.get(f"/api/invoices/{iid}/pdf")
    assert pdf.content.startswith(b"%PDF")
    assert bob.get(f"/api/invoices/{iid}/pdf").status_code == 404
    assert bob.post(f"/api/invoices/{iid}/pay").status_code == 404

    first = alice.post(f"/api/invoices/{iid}/pay").json()["redirect"].split("/")[-1]
    second = alice.post(f"/api/invoices/{iid}/pay").json()["redirect"].split("/")[-1]
    assert bob.post(f"/api/payments/{first}/finish", json={"ok": True}).status_code == 404
    done = alice.post(f"/api/payments/{first}/finish", json={"ok": True}).json()
    assert done["status"] == "paid"
    assert alice.post(f"/api/payments/{first}/finish", json={"ok": False}).json() == done
    assert alice.post(f"/api/payments/{second}/finish", json={"ok": True}).status_code == 409
    assert alice.post(f"/api/invoices/{iid}/pay").status_code == 409


def test_live_reading_reaches_websocket(users):
    alice, bob, _ = users
    with alice.websocket_connect(f"/ws/meters/{A}") as ws:
        bad = alice.post(f"/api/iot/{A}", json={"hour": 3, "kwh": 1}, headers={"X-Meter-Key": "x"})
        assert bad.status_code == 401
        alice.post(f"/api/iot/{A}", json={"hour": 3, "kwh": 500}, headers={"X-Meter-Key": auth.meter_key(A)})
        assert ws.receive_json()["alert"] == 1
    assert alice.get(f"/api/meters/{A}/live").json()["status"]["online"]
    with pytest.raises(WebSocketDisconnect):
        with bob.websocket_connect(f"/ws/meters/{A}") as ws:
            ws.receive_json()


def test_analytics_and_faults(users):
    alice, _, boss = users
    a = alice.get(f"/api/meters/{A}/analytics").json()
    assert len(a["anomaly"]["evidence"]) == 4 and a["recommendations"]
    assert a["forecast"]["low"] <= a["forecast"]["kwh"] <= a["forecast"]["high"]
    n = alice.post(f"/api/meters/{A}/faults", json={"text": "تست خرابی"}).json()["tracking"]
    assert boss.post(f"/api/admin/faults/{n}/close").status_code == 200


def test_login_rate_limit():
    c = TestClient(app)
    codes = [c.post("/api/auth/login", json={"username": "nobody", "password": "x"}).status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]


def test_hourly_heatmap_uses_only_recorded_readings(users):
    alice, bob, _ = users
    reading = alice.post(f"/api/iot/{A}", json={"hour": 7, "kwh": 2.75},
                         headers={"X-Meter-Key": auth.meter_key(A)})
    assert reading.status_code == 200
    from datetime import datetime
    day = datetime.now().date().isoformat()
    result = alice.get(f"/api/meters/{A}/hourly?day={day}")
    assert result.status_code == 200
    payload = result.json()
    assert payload["source"] == "recorded_meter_readings"
    assert payload["selected"]["readings"][7]["kwh"] == 2.75
    assert payload["selected"]["recorded_hours"] >= 1
    assert len(payload["selected"]["readings"]) == 24
    assert len(payload["weekly"]) == 7
    assert bob.get(f"/api/meters/{A}/hourly?day={day}").status_code == 404
    assert alice.get(f"/api/meters/{A}/hourly?day=not-a-date").status_code == 400
