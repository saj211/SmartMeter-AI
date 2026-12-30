"""Passwords (scrypt), server-side sessions, roles and meter ownership."""
import hashlib
import hmac
import re
import secrets
import sqlite3
import time
from collections import defaultdict

from fastapi import Depends, HTTPException, Request

from . import db

COOKIE = "session"
TTL = 8 * 3600
_failures = defaultdict(list)          # in memory: fine for one process only


def hash_password(password: str, salt: bytes = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"{salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    salt = bytes.fromhex(stored.split("$")[0])
    return hmac.compare_digest(hash_password(password, salt), stored)


def create_user(username: str, password: str, role: str = "customer") -> int:
    username = username.strip().lower()
    if not re.fullmatch(r"[a-z0-9_.]{3,30}", username):
        raise HTTPException(400, "نام کاربری: ۳ تا ۳۰ حرف انگلیسی، عدد، نقطه یا _")
    if not 8 <= len(password) <= 128:
        raise HTTPException(400, "گذرواژه باید بین ۸ تا ۱۲۸ نویسه باشد")
    try:
        with db.connect() as c:
            return c.execute("INSERT INTO users(username,password,role) VALUES(?,?,?)",
                             (username, hash_password(password), role)).lastrowid
    except sqlite3.IntegrityError:
        raise HTTPException(409, "این نام کاربری قبلاً ثبت شده است")


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def login(username: str, password: str, ip: str) -> str:
    key = (username.strip().lower(), ip)
    now = time.time()
    _failures[key] = [t for t in _failures[key] if now - t < 300]
    if len(_failures[key]) >= 5:
        raise HTTPException(429, "تلاش ناموفق زیاد؛ چند دقیقه بعد دوباره امتحان کنید")
    with db.connect() as c:
        user = c.execute("SELECT * FROM users WHERE username=?", (key[0],)).fetchone()
    if not user or not verify_password(password, user["password"]):
        _failures[key].append(now)
        raise HTTPException(401, "نام کاربری یا گذرواژه نادرست است")
    token = secrets.token_urlsafe(32)
    with db.connect() as c:
        c.execute("DELETE FROM sessions WHERE expires<?", (int(now),))
        c.execute("INSERT INTO sessions VALUES(?,?,?)", (_hash(token), user["id"], int(now + TTL)))
    return token


def logout(token: str):
    with db.connect() as c:
        c.execute("DELETE FROM sessions WHERE token_hash=?", (_hash(token),))


def user_from_token(token):
    if not token:
        return None
    with db.connect() as c:
        row = c.execute("""SELECT u.id,u.username,u.role FROM sessions s JOIN users u ON u.id=s.user_id
                           WHERE s.token_hash=? AND s.expires>?""",
                        (_hash(token), int(time.time()))).fetchone()
    return dict(row) if row else None


def current_user(request: Request):
    user = user_from_token(request.cookies.get(COOKIE))
    if not user:
        raise HTTPException(401, "وارد حساب شوید")
    return user


def admin(user=Depends(current_user)):
    if user["role"] != "admin":
        raise HTTPException(403, "دسترسی فقط برای مدیر")
    return user


def can_access(user, bill_id: str) -> bool:
    if user["role"] == "admin":
        return True
    with db.connect() as c:
        return c.execute("SELECT 1 FROM meters WHERE bill_id=? AND user_id=?",
                         (bill_id, user["id"])).fetchone() is not None


def activation_code(bill_id: str) -> str:
    """Proves the person holds the subscription; a real utility would send it by SMS."""
    return hmac.new(db.secret(), ("claim:" + bill_id).encode(), "sha256").hexdigest()[:10]


def meter_key(bill_id: str) -> str:
    """Secret installed in the physical meter."""
    return hmac.new(db.secret(), ("meter:" + bill_id).encode(), "sha256").hexdigest()
