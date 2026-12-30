"""Plays the role of the physical meter: python simulator.py <bill_id>"""
import random
import sys
import time

import httpx

if len(sys.argv) != 2:
    sys.exit(__doc__)
for n in range(48):
    hour = n % 24
    kwh = round(random.uniform(.15, .5) * (2.5 if 19 <= hour < 23 else 1), 3)
    r = httpx.post(f"http://127.0.0.1:8000/api/meter/{sys.argv[1]}", json={"hour": hour, "kwh": kwh})
    r.raise_for_status()
    print(f"hour={hour:02d} kwh={kwh} {r.json()}")
    time.sleep(.2)
