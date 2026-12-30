"""Invoices, a payment-gateway interface with a mock gateway, and PDF bills."""
import io
import secrets
import sqlite3

import arabic_reshaper
from bidi.algorithm import get_display
from fastapi import HTTPException
from reportlab.lib.pagesizes import A5
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from . import ai, db
from .config import bill_amount

for name, style in (("V", "Regular"), ("VB", "Bold")):
    pdfmetrics.registerFont(TTFont(name, str(db.ROOT / f"static/fonts/Vazirmatn-{style}.ttf")))


def ensure_invoices(bill_id, history, months=12):
    """Create the last `months` invoices once; issued invoices never change."""
    with db.connect() as c:
        have = c.execute("SELECT COUNT(*) FROM invoices WHERE bill_id=?", (bill_id,)).fetchone()[0]
        if have >= months:
            return
        for r in history.tail(months).itertuples():
            amount = round(bill_amount(r.kwh, None if r.pattern != r.pattern else r.pattern))
            anomaly = ai.is_anomaly(r.kwh, r.baseline)
            rw = ai.reward(r.kwh, r.baseline, r.pattern, anomaly)
            reward = min(int(rw["reward"]), amount)
            c.execute("INSERT OR IGNORE INTO invoices(bill_id,t,kwh,amount,reward,payable,reason)"
                      " VALUES(?,?,?,?,?,?,?)",
                      (bill_id, int(r.t), float(r.kwh), amount, reward, amount - reward, rw["reason"]))


class MockGateway:
    """Stands in for a bank gateway: no money moves.

    A real gateway has the same two steps: request() returns an `authority` and a
    payment page; verify() asks the bank, server to server, whether it was paid.
    """

    def __init__(self):
        self.decisions = {}

    def request(self, amount):
        authority = "MOCK-" + secrets.token_hex(12)
        return authority, f"/gateway/{authority}"

    def decide(self, authority, ok):
        self.decisions[authority] = ok

    def verify(self, authority, amount):
        if self.decisions.get(authority):
            return "REF" + secrets.token_hex(5).upper()
        return None


gateway = MockGateway()


def start_payment(invoice, user_id):
    with db.connect() as c:
        if c.execute("SELECT 1 FROM payments WHERE invoice_id=? AND status='paid'",
                     (invoice["id"],)).fetchone():
            raise HTTPException(409, "این صورتحساب قبلاً پرداخت شده است")
        authority, url = gateway.request(invoice["payable"])
        c.execute("INSERT INTO payments(invoice_id,user_id,authority,amount,status) VALUES(?,?,?,?,'pending')",
                  (invoice["id"], user_id, authority, invoice["payable"]))
    return url


def finish_payment(authority, user, ok):
    with db.connect() as c:
        p = c.execute("SELECT * FROM payments WHERE authority=?", (authority,)).fetchone()
    if not p or p["user_id"] != user["id"]:
        raise HTTPException(404, "تراکنش پیدا نشد")
    if p["status"] != "pending":                     # repeated callback: same answer
        return {"status": p["status"], "reference": p["reference"]}
    gateway.decide(authority, ok)
    reference = gateway.verify(authority, p["amount"])
    status = "paid" if reference else "failed"
    try:
        with db.connect() as c:
            c.execute("UPDATE payments SET status=?,reference=? WHERE authority=? AND status='pending'",
                      (status, reference, authority))
    except sqlite3.IntegrityError:
        raise HTTPException(409, "این صورتحساب قبلاً پرداخت شده است")
    return {"status": status, "reference": reference}


def fa(text):
    return get_display(arabic_reshaper.reshape(str(text)))


def pdf_bill(invoice, period, subscriber) -> bytes:
    buf = io.BytesIO()
    width, height = A5
    c = canvas.Canvas(buf, pagesize=A5)
    c.setFont("VB", 15)
    c.drawRightString(width - 30, height - 45, fa("صورتحساب برق (نمونه‌ی آزمایشی)"))
    rows = [("شناسه قبض", invoice["bill_id"]), ("دوره", period), ("نوع مشترک", subscriber["type"]),
            ("منطقه", subscriber["region"]), ("مصرف (کیلووات‌ساعت)", f"{invoice['kwh']:,.1f}"),
            ("مبلغ (تومان)", f"{invoice['amount']:,}"), ("پاداش (تومان)", f"{invoice['reward']:,}"),
            ("قابل پرداخت (تومان)", f"{invoice['payable']:,}"),
            ("وضعیت", "پرداخت شده" if invoice["reference"] else "پرداخت نشده")]
    if invoice["reference"]:
        rows.append(("کد پیگیری", invoice["reference"]))
    y = height - 90
    for label, value in rows:
        c.setFont("V", 11)
        c.drawRightString(width - 30, y, fa(label))
        c.setFont("VB", 11)
        c.drawString(30, y, fa(value))
        c.line(30, y - 8, width - 30, y - 8)
        y -= 28
    c.setFont("V", 8)
    c.drawRightString(width - 30, 30, fa("داده‌ها مصنوعی‌اند؛ این سند ارزش مالی ندارد."))
    c.save()
    return buf.getvalue()
