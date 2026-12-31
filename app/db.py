"""SQLite storage. One short-lived connection per operation."""
import os
import secrets
import sqlite3
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL,
  password TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('admin','customer')),
  created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL, expires INTEGER);
CREATE TABLE IF NOT EXISTS meters(bill_id TEXT PRIMARY KEY, user_id INTEGER NOT NULL, nickname TEXT);
CREATE TABLE IF NOT EXISTS invoices(id INTEGER PRIMARY KEY, bill_id TEXT, t INTEGER, kwh REAL,
  amount INTEGER, reward INTEGER, payable INTEGER, reason TEXT, UNIQUE(bill_id,t));
CREATE TABLE IF NOT EXISTS payments(id INTEGER PRIMARY KEY, invoice_id INTEGER, user_id INTEGER,
  authority TEXT UNIQUE, amount INTEGER, status TEXT, reference TEXT,
  created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE UNIQUE INDEX IF NOT EXISTS one_success ON payments(invoice_id) WHERE status='paid';
CREATE TABLE IF NOT EXISTS faults(id INTEGER PRIMARY KEY, bill_id TEXT, text TEXT,
  status TEXT DEFAULT 'open', created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS live(id INTEGER PRIMARY KEY, bill_id TEXT, hour INTEGER, kwh REAL,
  expected REAL, alert INTEGER, ts REAL);
CREATE INDEX IF NOT EXISTS live_meter ON live(bill_id,id);
"""


def path() -> str:
    return os.getenv("SMARTMETER_DB", str(ROOT / "smartmeter.db"))


@contextmanager
def connect():
    c = sqlite3.connect(path(), timeout=10)
    c.row_factory = sqlite3.Row
    try:
        with c:
            yield c
    finally:
        c.close()


def init():
    with connect() as c:
        c.executescript(SCHEMA)
        c.execute("INSERT OR IGNORE INTO settings VALUES('secret',?)", (secrets.token_hex(32),))


def secret() -> bytes:
    with connect() as c:
        return bytes.fromhex(c.execute("SELECT value FROM settings WHERE key='secret'").fetchone()[0])
