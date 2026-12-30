"""Live readings: alerting, connection status, WebSocket fan-out, demo meter."""
import asyncio
import random
import time
from collections import defaultdict

from . import db

ONLINE_SECONDS = 15
MIN_EXPECTED = 0.05


class Hub:
    def __init__(self):
        self.clients = defaultdict(set)
        self.demos = {}

    def status(self, bill_id):
        with db.connect() as c:
            row = c.execute("SELECT ts FROM live WHERE bill_id=? ORDER BY id DESC LIMIT 1", (bill_id,)).fetchone()
        return {"online": bool(row and time.time() - row["ts"] <= ONLINE_SECONDS),
                "last_seen": row["ts"] if row else None, "demo": bill_id in self.demos}

    def recent(self, bill_id, limit=48):
        with db.connect() as c:
            rows = c.execute("SELECT hour,kwh,expected,alert,ts FROM live WHERE bill_id=? ORDER BY id DESC LIMIT ?",
                             (bill_id, limit)).fetchall()
        return [dict(r) for r in reversed(rows)]

    async def ingest(self, bill_id, hour, kwh, expected):
        """`expected` comes from the household's monthly forecast and 24h profile."""
        alert = int(kwh > 2.5 * max(expected, MIN_EXPECTED))
        reading = {"hour": hour, "kwh": round(kwh, 3), "expected": round(expected, 3),
                   "alert": alert, "ts": time.time()}
        with db.connect() as c:
            c.execute("INSERT INTO live(bill_id,hour,kwh,expected,alert,ts) VALUES(?,?,?,?,?,?)",
                      (bill_id, hour, reading["kwh"], reading["expected"], alert, reading["ts"]))
            c.execute("DELETE FROM live WHERE bill_id=? AND id NOT IN "
                      "(SELECT id FROM live WHERE bill_id=? ORDER BY id DESC LIMIT 500)", (bill_id, bill_id))
        for ws in list(self.clients[bill_id]):
            try:
                await ws.send_json(reading)
            except Exception:                        # client went away
                self.clients[bill_id].discard(ws)
        return reading

    def start_demo(self, bill_id, curve, interval=1.5, steps=96):
        """One reading every `interval` seconds stands for one hour; hour 20 has a spike."""
        if bill_id in self.demos:
            return

        async def run():
            try:
                for i in range(steps):
                    hour = (17 + i) % 24
                    kwh = curve[hour] * random.uniform(0.75, 1.25) * (4 if i == 3 else 1)
                    await self.ingest(bill_id, hour, kwh, curve[hour])
                    await asyncio.sleep(interval)
            finally:
                self.demos.pop(bill_id, None)

        self.demos[bill_id] = asyncio.get_running_loop().create_task(run())

    def stop_demo(self, bill_id):
        task = self.demos.pop(bill_id, None)
        if task:
            task.cancel()


hub = Hub()
