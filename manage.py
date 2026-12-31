"""python manage.py demo           create an admin and a customer with random passwords
python manage.py admin <name>   create an admin (asks for the password)
python manage.py key <bill_id>  print the device key of a meter"""
import getpass
import secrets
import sys

from fastapi import HTTPException

from app import auth, billid, db
from app.data import generate

db.init()
cmd = sys.argv[1] if len(sys.argv) > 1 else ""
try:
    if cmd == "demo":
        ids = list(generate()[0].index[:2])
        for name, role in (("admin", "admin"), ("zahra", "customer")):
            password = secrets.token_urlsafe(9)
            uid = auth.create_user(name, password, role)
            print(f"{role:8}  username: {name}  password: {password}")
            if role == "customer":
                with db.connect() as c:
                    for bid, nick in zip(ids, ("خانه", "محل کار")):
                        c.execute("INSERT OR IGNORE INTO meters VALUES(?,?,?)", (bid, uid, nick))
    elif cmd == "admin" and len(sys.argv) == 3:
        auth.create_user(sys.argv[2], getpass.getpass(), "admin")
    elif cmd == "key" and len(sys.argv) == 3:
        print(auth.meter_key(billid.parse(sys.argv[2])["bill_id"]))
    else:
        print(__doc__)
except HTTPException as e:
    sys.exit(f"{e.detail} (برای شروع دوباره فایل smartmeter.db را پاک کنید)")
