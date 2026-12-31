"""Run: uvicorn app.main:app  ->  http://127.0.0.1:8000"""
import hmac
import os
from urllib.parse import urlsplit

import numpy as np
import pandas as pd
from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import ai, analytics, auth, billid, billing, db
from .config import REGION_FA, TYPE_FA, bill_amount, pattern_for
from .data import generate
from .live import hub

MONTHS = "فروردین اردیبهشت خرداد تیر مرداد شهریور مهر آبان آذر دی بهمن اسفند".split()

db.init()
subs, readings = generate()
df = ai.build_features(subs, readings)
scores = ai.score(df[df.t >= 12])
frame = ai.forecast_frame(df)
model = ai.train_forecaster(frame, last_train_t=35)
band = analytics.Forecaster(frame, last_train_t=35)
LAST_T = int(df.t.max())
histories = {bid: h.sort_values("t") for bid, h in df.groupby("bill_id")}

app = FastAPI(title="Smart Meter")
app.mount("/static", StaticFiles(directory=db.ROOT / "static"), name="static")


@app.middleware("http")
async def security(request: Request, call_next):
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD") and origin and urlsplit(origin).netloc != request.headers.get("host"):
        return JSONResponse({"detail": "درخواست از مبدأ نامعتبر"}, 403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


def parse_bill(bill_id: str) -> str:
    try:
        return billid.parse(bill_id)["bill_id"]
    except ValueError as e:
        raise HTTPException(400, str(e))


def meter(bill_id: str, user=Depends(auth.current_user)) -> str:
    """Dependency for every per-meter route. Unknown and foreign meters look the same."""
    bid = parse_bill(bill_id)
    if bid not in histories or not auth.can_access(user, bid):
        raise HTTPException(404, "این کنتور در حساب شما نیست")
    return bid


def period(t):
    return f"{MONTHS[t % 12]} {1402 + t // 12}"


def num(x, digits=1):
    return None if x is None or not np.isfinite(x) else round(float(x), digits)


def forecast(bid):
    sub, h = subs.loc[bid], histories[bid]
    value, month = ai.forecast_next(model, df, bid)
    k, last = h.kwh.to_numpy(), h.iloc[-1]
    x = pd.DataFrame([[np.log(k[-1] / k[-13]), month, ai.REGIONS.index(last.region),
                       {"agricultural": 0, "commercial": 1, "residential": 2}[last.type],
                       np.log(k[-12] / k[-13])]], columns=ai.FEATURES)
    low, high = band.interval(x)
    low, high = float(k[-12] * np.exp(low[0])), float(k[-12] * np.exp(high[0]))
    return {"month": MONTHS[month - 1], "month_no": month, "kwh": num(value),
            "low": num(min(low, value)), "high": num(max(high, value)),
            "pattern": num(pattern_for(sub.region, month, sub.type), 0)}


def hourly_curve(bid):
    total = forecast(bid)["kwh"] / 30
    return [float(total * share) for share in subs.loc[bid].profile]


# ---------- accounts ----------
class Credentials(BaseModel):
    username: str = Field(max_length=30)
    password: str = Field(max_length=128)


@app.get("/")
def index():
    return FileResponse(db.ROOT / "static" / "index.html")


@app.post("/api/auth/register")
def register(body: Credentials):
    auth.create_user(body.username, body.password)      # role is always customer
    return {"ok": True}


@app.post("/api/auth/login")
def login(body: Credentials, request: Request, response: Response):
    token = auth.login(body.username, body.password, request.client.host)
    response.set_cookie(auth.COOKIE, token, max_age=auth.TTL, httponly=True, samesite="strict",
                        secure=os.getenv("SMARTMETER_HTTPS") == "1")
    return {"ok": True}


@app.post("/api/auth/logout")
def logout(request: Request, response: Response, user=Depends(auth.current_user)):
    auth.logout(request.cookies[auth.COOKIE])
    response.delete_cookie(auth.COOKIE)
    return {"ok": True}


@app.get("/api/me")
def me(user=Depends(auth.current_user)):
    with db.connect() as c:
        rows = c.execute("SELECT bill_id,nickname FROM meters WHERE user_id=?", (user["id"],)).fetchall()
    return {**user, "meters": [dict(r) for r in rows]}


class Claim(BaseModel):
    bill_id: str
    code: str = Field(max_length=20)
    nickname: str = Field("", max_length=30)


@app.post("/api/me/meters")
def claim(body: Claim, user=Depends(auth.current_user)):
    bid = parse_bill(body.bill_id)
    if bid not in histories or not hmac.compare_digest(body.code.strip().encode(), auth.activation_code(bid).encode()):
        raise HTTPException(400, "شناسه قبض یا کد فعال‌سازی نادرست است")
    with db.connect() as c:
        owner = c.execute("SELECT user_id FROM meters WHERE bill_id=?", (bid,)).fetchone()
        if owner and owner["user_id"] != user["id"]:
            raise HTTPException(409, "این کنتور به حساب دیگری متصل است")
        c.execute("INSERT OR REPLACE INTO meters VALUES(?,?,?)", (bid, user["id"], body.nickname.strip()))
    return {"ok": True}


@app.delete("/api/me/meters/{bill_id}")
def unclaim(bill_id: str, user=Depends(auth.current_user)):
    bid = parse_bill(bill_id)
    with db.connect() as c:
        c.execute("DELETE FROM meters WHERE bill_id=? AND user_id=?", (bid, user["id"]))
    hub.stop_demo(bid)
    return {"ok": True}


# ---------- dashboard and analytics ----------
@app.get("/api/meters/{bill_id}/dashboard")
def dashboard(bid: str = Depends(meter)):
    sub, h = subs.loc[bid], histories[bid]
    last, s = h.iloc[-1], scores.loc[h.index[-1]]
    return {
        "bill_id": bid, "type": TYPE_FA[sub.type], "region": REGION_FA[sub.region],
        "month": period(int(last.t)), "kwh": num(last.kwh), "pattern": num(last.pattern, 0),
        "score": num(s.score), "class": s.cls,
        "parts": {k: num(s[k]) for k in ("pattern", "improvement", "peak", "peer")},
        "change": num((last.kwh / last.lag12 - 1) * 100),
        "anomaly": ai.is_anomaly(last.kwh, last.baseline),
        "forecast": forecast(bid), "status": hub.status(bid),
        "history": [{"label": period(int(r.t)), "kwh": num(r.kwh), "pattern": num(r.pattern, 0),
                     "last_year": num(r.lag12), "peers": num(r.peer_median)} for r in h.tail(12).itertuples()],
        "profile": [round(float(v) * 100, 2) for v in sub.profile],
    }


@app.get("/api/meters/{bill_id}/analytics")
def analyse(bid: str = Depends(meter)):
    sub, h = subs.loc[bid], histories[bid]
    f = forecast(bid)
    profile = np.array(sub.profile)
    return {"anomaly": analytics.explain_anomaly(h), "seasonal": analytics.seasonal(h),
            "forecast": f,
            "pattern_hours": {"peak_hour": int(profile.argmax()), "low_hour": int(profile.argmin()),
                              "peak_share": num(profile[19:23].sum() * 100)},
            "recommendations": analytics.recommendations(sub.type, sub.region, f["month_no"], f["kwh"], profile)}


@app.get("/api/meters/{bill_id}/simulate")
def simulate(reduce: float = 10, bid: str = Depends(meter)):
    if not 0 <= reduce <= 50:
        raise HTTPException(400, "درصد کاهش باید بین ۰ تا ۵۰ باشد")
    f, sub = forecast(bid), subs.loc[bid]
    pattern = pattern_for(sub.region, f["month_no"], sub.type)
    kwh = f["kwh"] * (1 - reduce / 100)
    return {"kwh": num(kwh), "bill": round(bill_amount(kwh, pattern)),
            "saving": round(bill_amount(f["kwh"], pattern) - bill_amount(kwh, pattern))}


# ---------- billing ----------
def invoices(bid):
    billing.ensure_invoices(bid, histories[bid])
    with db.connect() as c:
        rows = c.execute("""SELECT i.*, p.reference, p.created AS paid_at FROM invoices i
            LEFT JOIN payments p ON p.invoice_id=i.id AND p.status='paid'
            WHERE i.bill_id=? ORDER BY i.t DESC""", (bid,)).fetchall()
    return [{**dict(r), "period": period(r["t"])} for r in rows]


def find_invoice(invoice_id: int, user):
    with db.connect() as c:
        row = c.execute("SELECT bill_id FROM invoices WHERE id=?", (invoice_id,)).fetchone()
    if not row or not auth.can_access(user, row["bill_id"]):
        raise HTTPException(404, "صورتحساب پیدا نشد")
    return next(i for i in invoices(row["bill_id"]) if i["id"] == invoice_id)


@app.get("/api/meters/{bill_id}/invoices")
def list_invoices(bid: str = Depends(meter)):
    return invoices(bid)


@app.get("/api/meters/{bill_id}/payments")
def payment_history(bid: str = Depends(meter)):
    with db.connect() as c:
        rows = c.execute("""SELECT p.status,p.reference,p.amount,p.created,i.t FROM payments p
            JOIN invoices i ON i.id=p.invoice_id WHERE i.bill_id=? ORDER BY p.id DESC""", (bid,)).fetchall()
    return [{**dict(r), "period": period(r["t"])} for r in rows]


@app.get("/api/invoices/{invoice_id}/pdf")
def invoice_pdf(invoice_id: int, user=Depends(auth.current_user)):
    inv = find_invoice(invoice_id, user)
    sub = subs.loc[inv["bill_id"]]
    data = billing.pdf_bill(inv, inv["period"], {"type": TYPE_FA[sub.type], "region": REGION_FA[sub.region]})
    return Response(data, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="bill-{invoice_id}.pdf"'})


@app.post("/api/invoices/{invoice_id}/pay")
def pay(invoice_id: int, user=Depends(auth.current_user)):
    return {"redirect": billing.start_payment(find_invoice(invoice_id, user), user["id"])}


@app.get("/gateway/{authority}")
def gateway_page(authority: str):
    return FileResponse(db.ROOT / "static" / "gateway.html")


class Decision(BaseModel):
    ok: bool


@app.post("/api/payments/{authority}/finish")
def finish(authority: str, body: Decision, user=Depends(auth.current_user)):
    return billing.finish_payment(authority, user, body.ok)


# ---------- faults and outages ----------
class Fault(BaseModel):
    text: str = Field(min_length=3, max_length=500)


@app.post("/api/meters/{bill_id}/faults")
def report_fault(body: Fault, bid: str = Depends(meter)):
    with db.connect() as c:
        cur = c.execute("INSERT INTO faults(bill_id,text) VALUES(?,?)", (bid, body.text))
    return {"tracking": cur.lastrowid}


@app.get("/api/meters/{bill_id}/service")
def service(bid: str = Depends(meter)):
    start = 9 + 2 * (int(bid[:8]) % 5)
    with db.connect() as c:
        rows = c.execute("SELECT id,text,status,created FROM faults WHERE bill_id=? ORDER BY id DESC", (bid,)).fetchall()
    return {"outages": [{"day": "شنبه", "from": start, "to": start + 2}], "faults": [dict(r) for r in rows]}


# ---------- IoT ----------
class Reading(BaseModel):
    hour: int = Field(ge=0, le=23)
    kwh: float = Field(ge=0, le=1000, allow_inf_nan=False)


@app.post("/api/iot/{bill_id}")
async def iot(bill_id: str, r: Reading, x_meter_key: str = Header("")):
    """Called by the meter device, authenticated with its own key (not a user session)."""
    bid = parse_bill(bill_id)
    if bid not in histories or not hmac.compare_digest(x_meter_key.encode(), auth.meter_key(bid).encode()):
        raise HTTPException(401, "کلید کنتور نادرست است")
    return await hub.ingest(bid, r.hour, r.kwh, hourly_curve(bid)[r.hour])


@app.get("/api/meters/{bill_id}/live")
def live_data(bid: str = Depends(meter)):
    return {"status": hub.status(bid), "readings": hub.recent(bid)}


@app.get("/api/meters/{bill_id}/hourly")
def hourly_data(day: str | None = None, bid: str = Depends(meter)):
    """Return only recorded meter readings; never fabricate historical hourly usage."""
    from datetime import date, datetime, timedelta
    try:
        selected = date.fromisoformat(day) if day else datetime.now().date()
    except ValueError:
        raise HTTPException(400, "تاریخ نامعتبر است؛ قالب YYYY-MM-DD را وارد کنید")
    with db.connect() as c:
        rows = c.execute(
            "SELECT hour,kwh,expected,alert,ts FROM live WHERE bill_id=? ORDER BY id DESC LIMIT 500",
            (bid,),
        ).fetchall()
    # A reading belongs to its recorded calendar day and reported meter hour.
    by_day = {}
    for row in rows:
        stamp = datetime.fromtimestamp(row["ts"])
        key = stamp.date().isoformat()
        hour = int(row["hour"])
        by_day.setdefault(key, {})
        if hour not in by_day[key]:
            by_day[key][hour] = dict(row)
    def pack(day_key):
        slots = [by_day.get(day_key, {}).get(h) for h in range(24)]
        available = [x for x in slots if x is not None]
        values = [x["kwh"] for x in available]
        total = round(sum(values), 3) if values else None
        peak = max(available, key=lambda x: x["kwh"], default=None)
        low = min(available, key=lambda x: x["kwh"], default=None)
        return {
            "date": day_key,
            "readings": [{"hour": h, **slots[h]} if slots[h] is not None else None for h in range(24)],
            "recorded_hours": len(available), "total_kwh": total,
            "average_kwh": round(total / len(available), 3) if available else None,
            "peak_hour": peak["hour"] if peak else None,
            "low_hour": low["hour"] if low else None,
        }
    weekly = [pack((selected - timedelta(days=i)).isoformat()) for i in range(6, -1, -1)]
    return {"selected": pack(selected.isoformat()), "weekly": weekly,
            "source": "recorded_meter_readings", "note": "فقط قرائت‌های ثبت‌شده نمایش داده می‌شوند؛ خانه خالی یعنی داده‌ای ثبت نشده است."}


@app.post("/api/meters/{bill_id}/demo")
async def demo_on(bid: str = Depends(meter)):
    hub.start_demo(bid, hourly_curve(bid))
    return {"ok": True}


@app.delete("/api/meters/{bill_id}/demo")
async def demo_off(bid: str = Depends(meter)):
    hub.stop_demo(bid)
    return {"ok": True}


@app.websocket("/ws/meters/{bill_id}")
async def stream(ws: WebSocket, bill_id: str):
    token = ws.cookies.get(auth.COOKIE)
    user = auth.user_from_token(token)
    origin = ws.headers.get("origin")
    try:
        bid = parse_bill(bill_id)
    except HTTPException:
        bid = None
    if (not user or bid not in histories or not auth.can_access(user, bid)
            or (origin and urlsplit(origin).netloc != ws.headers.get("host"))):
        await ws.close(code=1008)
        return
    await ws.accept()
    hub.clients[bid].add(ws)
    try:
        while True:
            await ws.receive_text()                  # client pings
            if auth.user_from_token(token) is None or not auth.can_access(user, bid):
                await ws.close(code=1008)
                break
    except WebSocketDisconnect:
        pass
    finally:
        hub.clients[bid].discard(ws)


# ---------- admin ----------
@app.get("/api/admin/overview")
def overview(user=Depends(auth.admin)):
    last = df[df.t == LAST_T]
    s = scores.loc[last.index]
    with db.connect() as c:
        count = lambda q: c.execute(q).fetchone()[0]
        totals = {"users": count("SELECT COUNT(*) FROM users"),
                  "claimed": count("SELECT COUNT(*) FROM meters"),
                  "open_faults": count("SELECT COUNT(*) FROM faults WHERE status='open'"),
                  "revenue": count("SELECT COALESCE(SUM(amount),0) FROM payments WHERE status='paid'")}
    return {**totals, "subscribers": len(subs), "classes": s.cls.value_counts().to_dict(),
            "anomalies": int(sum(ai.is_anomaly(k, b) for k, b in zip(last.kwh, last.baseline))),
            "monthly": [{"label": period(t), "mwh": round(float(v) / 1000, 1)}
                        for t, v in df[df.t >= 24].groupby("t").kwh.sum().items()]}


@app.get("/api/admin/subscribers")
def subscribers(q: str = "", page: int = 0, user=Depends(auth.admin)):
    ids = [b for b in subs.index if q.strip() in b]
    page = max(page, 0)
    out = []
    for bid in ids[page * 20:(page + 1) * 20]:
        h = histories[bid]
        s = scores.loc[h.index[-1]]
        out.append({"bill_id": bid, "type": TYPE_FA[subs.type[bid]], "region": REGION_FA[subs.region[bid]],
                    "score": num(s.score), "class": s.cls,
                    "anomaly": ai.is_anomaly(h.kwh.iloc[-1], h.baseline.iloc[-1]),
                    "code": auth.activation_code(bid)})
    return {"total": len(ids), "items": out}


@app.get("/api/admin/faults")
def all_faults(user=Depends(auth.admin)):
    with db.connect() as c:
        return [dict(r) for r in c.execute("SELECT * FROM faults ORDER BY id DESC LIMIT 100")]


@app.post("/api/admin/faults/{fault_id}/close")
def close_fault(fault_id: int, user=Depends(auth.admin)):
    with db.connect() as c:
        if not c.execute("UPDATE faults SET status='closed' WHERE id=?", (fault_id,)).rowcount:
            raise HTTPException(404, "گزارش پیدا نشد")
    return {"ok": True}
