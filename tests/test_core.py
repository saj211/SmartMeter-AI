import math
import os
import tempfile

import numpy as np
import pytest

os.environ["SMARTMETER_DB"] = os.path.join(tempfile.mkdtemp(), "t.db")

from fastapi.testclient import TestClient

from app import ai, billid
from app.config import SUPPLY_COST, bill_amount, pattern_for
from app.main import app, subs

client = TestClient(app)


def test_bill_id_roundtrip_and_check_digit():
    bid = billid.make(12345678, 101)
    assert billid.parse(bid)["company"] == "101"
    wrong = bid[:-1] + str((int(bid[-1]) + 1) % 10)
    with pytest.raises(ValueError):
        billid.parse(wrong)


def test_patterns():
    assert pattern_for("normal", 1) == 200
    assert pattern_for("normal", 4) == 300
    assert pattern_for("normal", 4, "commercial") is None


def test_bill_is_increasing():
    values = [bill_amount(k, 200) for k in range(0, 900, 10)]
    assert values == sorted(values)


@pytest.mark.parametrize("kwh", [50, 150, 190, 250, 600])
def test_reward_never_exceeds_share_of_net_gain(kwh):
    base = kwh * 1.2
    r = ai.reward(kwh, base, 200)
    net = SUPPLY_COST * (base - kwh) - (bill_amount(base, 200) - bill_amount(kwh, 200))
    assert r["reward"] <= max(0, ai.SHARE * net) + 1


def test_no_reward_for_anomaly_or_missing_history():
    assert ai.reward(100, 200, 200, anomaly=True)["reward"] == 0
    assert ai.reward(100, math.nan, 200)["reward"] == 0


def test_api_flow():
    bid = subs.index[0]
    assert client.get("/").status_code == 200
    d = client.get(f"/api/subscribers/{bid}").json()
    assert 0 <= d["score"] <= 100 and len(d["history"]) == 12
    assert client.get(f"/api/subscribers/{bid}/simulate?reduce=10").status_code == 200
    assert client.post(f"/api/subscribers/{bid}/pay").json()["ok"]
    assert client.get(f"/api/subscribers/{bid}").json()["bill"]["paid"]
    assert client.post(f"/api/subscribers/{bid}/faults", json={"text": "تست خرابی"}).status_code == 200
    assert client.get(f"/api/subscribers/{bid}/outages").status_code == 200
    assert client.post(f"/api/meter/{bid}", json={"hour": 20, "kwh": 1}).json()["peak"]


def test_every_subscriber_renders():
    for bid in subs.index:
        assert client.get(f"/api/subscribers/{bid}").status_code == 200, bid


def test_bad_input():
    assert client.get("/api/subscribers/123").status_code == 400
    assert client.get("/api/subscribers/" + billid.make(99999999, 100)).status_code == 404
