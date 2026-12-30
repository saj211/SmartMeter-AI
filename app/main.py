"""Run: uvicorn app.main:app  ->  http://127.0.0.1:8000"""
import os
import sqlite3
from contextlib import closing
from pathlib import Path

import numpy as np
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import ai, billid
from .config import PEAK_HOURS, REGION_FA, TYPE_FA, bill_amount, pattern_for
from .data import generate

ROOT = Path(__file__).resolve().parent.parent
DB = os.getenv("SMARTMETER_DB", str(ROOT / "smartmeter.db"))
MONTHS = "فروردین اردیبهشت خرداد تیر مرداد شهریور مهر آبان آذر دی بهمن اسفند".split()

subs, readings = generate()
df = ai.build_features(subs, readings)
scores = ai.score(df[df.t >= 12])
model = ai.train_forecaster(ai.forecast_frame(df), last_train_t=35)
kmeans, _ = ai.cluster_profiles(subs)
subs["cluster"] = kmeans.labels_
LAST_T = int(df.t.max())


def db():
    return sqlite3.connect(DB)


with closing(db()) as c, c:
    c.executescript("""
      CREATE TABLE IF NOT EXISTS payments(bill_id TEXT, t INTEGER, amount REAL,
        at TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(bill_id, t));
      CREATE TABLE IF NOT EXISTS faults(id INTEGER PRIMARY KEY, bill_id TEXT, text TEXT,
        at TEXT DEFAULT CURRENT_TIMESTAMP);
      CREATE TABLE IF NOT EXISTS meter(bill_id TEXT, hour INTEGER, kwh REAL,
        at TEXT DEFAULT CURRENT_TIMESTAMP);
    """)

app = FastAPI(title="Smart Meter")
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")


def find(bill_id: str):
    try:
        bid = billid.parse(bill_id)["bill_id"]
    except ValueError as e:
        raise HTTPException(400, str(e))
    if bid not in subs.index:
        raise HTTPException(404, "این شناسه در پایگاه مشترکین نیست")
    return bid, subs.loc[bid], df[df.bill_id == bid].sort_values("t")


def num(x, digits=1):
    return None if x is None or not np.isfinite(x) else round(float(x), digits)


def advice(parts, profile):
    tips = []
    if parts.peak < 60:
        tips.append("بخشی از کار لباسشویی و ظرفشویی را از ساعت ۱۹ تا ۲۳ به ساعت دیگری ببرید.")
    if parts.ratio > 1:
        tips.append("مصرف شما از الگو بالاتر است؛ دمای کولر را روی ۲۵ درجه بگذارید.")
    if int(np.argmax(profile)) < 6:
        tips.append("بیشترین مصرف شما نیمه‌شب است؛ وسایل روشن‌مانده را بررسی کنید.")
    if parts.improvement < 40:
        tips.append("مصرف نسبت به پارسال بیشتر شده است.")
    return tips or ["روند مصرف شما خوب است."]


@app.get("/")
def index():
    return FileResponse(ROOT / "static" / "index.html")


@app.get("/api/demo")
def demo():
    """A few sample subscribers, one per class."""
    last = scores.loc[df.index[df.t == LAST_T]]
    out = []
    for cls in (ai.GOOD, ai.NORMAL, ai.HEAVY):
        for i in last[last.cls == cls].index[:2]:
            out.append({"bill_id": df.bill_id[i], "label": f"{cls} - {TYPE_FA[df.type[i]]}"})
    return out


@app.get("/api/subscribers/{bill_id}")
def dashboard(bill_id: str):
    bid, sub, h = find(bill_id)
    last = h.iloc[-1]
    s = scores.loc[h.index[-1]]
    anomaly = bool(abs(np.log(last.kwh / last.baseline)) > 0.5)
    forecast, next_month = ai.forecast_next(model, df, bid)
    next_pattern = pattern_for(sub.region, next_month, sub.type)
    with closing(db()) as c:
        paid = c.execute("SELECT 1 FROM payments WHERE bill_id=? AND t=?", (bid, LAST_T)).fetchone()
    rw = ai.reward(last.kwh, last.baseline, last.pattern, anomaly)
    bill = bill_amount(last.kwh, pattern_for(sub.region, int(last.month), sub.type))
    return {
        "bill_id": bid, "type": TYPE_FA[sub.type], "region": REGION_FA[sub.region],
        "month": MONTHS[int(last.month) - 1], "kwh": num(last.kwh), "pattern": num(last.pattern, 0),
        "score": num(s.score), "class": s.cls,
        "parts": {k: num(s[k]) for k in ("pattern", "improvement", "peak", "peer")},
        "anomaly": anomaly,
        "bill": {"amount": round(bill), "reward": rw["reward"], "payable": round(bill - rw["reward"]),
                 "paid": bool(paid)},
        "incentive": rw,
        "forecast": {"month": MONTHS[next_month - 1], "kwh": num(forecast),
                     "pattern": num(next_pattern, 0)},
        "history": [{"month": MONTHS[int(r.month) - 1], "year": 1402 + int(r.t) // 12,
                     "kwh": num(r.kwh), "pattern": num(r.pattern, 0)}
                    for r in h.tail(12).itertuples()],
        "profile": [round(float(v) * 100, 2) for v in sub.profile],
        "tips": advice(s, sub.profile),
    }


@app.get("/api/subscribers/{bill_id}/simulate")
def simulate(bill_id: str, reduce: float = 10):
    """What if next month's use is `reduce` percent below the forecast?"""
    bid, sub, h = find(bill_id)
    if not 0 <= reduce <= 50:
        raise HTTPException(400, "درصد کاهش باید بین ۰ تا ۵۰ باشد")
    forecast, month = ai.forecast_next(model, df, bid)
    pattern = pattern_for(sub.region, month, sub.type)
    kwh = forecast * (1 - reduce / 100)
    return {"kwh": num(kwh), "bill": round(bill_amount(kwh, pattern)),
            "saving": round(bill_amount(forecast, pattern) - bill_amount(kwh, pattern))}


@app.post("/api/subscribers/{bill_id}/pay")
def pay(bill_id: str):
    """Simulated payment: no bank gateway is connected."""
    data = dashboard(bill_id)
    with closing(db()) as c, c:
        c.execute("INSERT OR IGNORE INTO payments(bill_id,t,amount) VALUES(?,?,?)",
                  (data["bill_id"], LAST_T, data["bill"]["payable"]))
    return {"ok": True, "simulated": True}


class Fault(BaseModel):
    text: str = Field(min_length=3, max_length=500)


@app.post("/api/subscribers/{bill_id}/faults")
def fault(bill_id: str, body: Fault):
    bid, *_ = find(bill_id)
    with closing(db()) as c, c:
        cur = c.execute("INSERT INTO faults(bill_id,text) VALUES(?,?)", (bid, body.text))
    return {"tracking": cur.lastrowid}


@app.get("/api/subscribers/{bill_id}/outages")
def outages(bill_id: str):
    bid, *_ = find(bill_id)
    start = 9 + 2 * (int(bid[:8]) % 5)
    return {"sample": True, "slots": [{"day": "شنبه", "from": start, "to": start + 2}]}


class Reading(BaseModel):
    hour: int = Field(ge=0, le=23)
    kwh: float = Field(ge=0, le=1000)


@app.post("/api/meter/{bill_id}")
def meter(bill_id: str, r: Reading):
    """Endpoint the (simulated) meter sends hourly readings to."""
    bid, sub, _ = find(bill_id)
    with closing(db()) as c, c:
        avg = c.execute("SELECT AVG(kwh), COUNT(*) FROM meter WHERE bill_id=? AND hour=?",
                        (bid, r.hour)).fetchone()
        c.execute("INSERT INTO meter(bill_id,hour,kwh) VALUES(?,?,?)", (bid, r.hour, r.kwh))
    spike = avg[1] >= 5 and r.kwh > 3 * max(avg[0], 0.1)
    return {"stored": True, "peak": r.hour in PEAK_HOURS, "spike": spike}
