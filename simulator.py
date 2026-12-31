"""Plays the physical meter: python simulator.py <bill_id> <meter_key>"""
import random
import sys
import time

import httpx

if len(sys.argv) != 3:
    sys.exit(__doc__)
bill_id, key = sys.argv[1:]
for n in range(96):
    hour = n % 24
    kwh = round(random.uniform(.1, .4) * (2 if 19 <= hour < 23 else 1), 3)
    r = httpx.post(f"http://127.0.0.1:8000/api/iot/{bill_id}", headers={"X-Meter-Key": key},
                   json={"hour": hour, "kwh": kwh})
    r.raise_for_status()
    print(r.json())
    time.sleep(2)
