"""Seeded synthetic smart-meter data (no real subscriber data)."""
import numpy as np
import pandas as pd

from . import billid
from .config import pattern_for

ARCHETYPES = {          # (centre hour, width, height) bumps over a base load of 1
    "evening": [(21, 2.5, 2.5)],
    "daytime": [(13, 3.5, 2.0)],
    "morning_evening": [(7, 1.5, 2.0), (20, 2.0, 1.5)],
    "night": [(1, 2.5, 2.2)],
}
N_MONTHS = 36           # 1402..1404


def _profile(kind, rng):
    h = np.arange(24)
    y = np.ones(24)
    for c, w, a in ARCHETYPES[kind]:
        d = np.minimum(abs(h - c), 24 - abs(h - c))
        y += a * np.exp(-0.5 * (d / w) ** 2)
    y *= rng.lognormal(0, 0.18, 24)
    return y / y.sum()


def generate(n=900, seed=42):
    rng = np.random.default_rng(seed)
    subs, rows = [], []
    for i in range(n):
        ctype = rng.choice(["residential", "commercial", "agricultural"], p=[.85, .10, .05])
        region = rng.choice(["normal", "hot1", "hot2", "hot3", "hot4"], p=[.55, .10, .10, .10, .15])
        kind = rng.choice(list(ARCHETYPES))
        habit = rng.lognormal(-0.2, 0.40)              # household consumption level
        trend = rng.normal(0, 0.05)                    # yearly drift
        bid = billid.make(10_000_000 + i, 100 + list(["normal", "hot1", "hot2", "hot3", "hot4"]).index(region))
        subs.append(dict(bill_id=bid, type=ctype, region=region, archetype=kind,
                         profile=_profile(kind, rng)))
        for t in range(N_MONTHS):
            month = t % 12 + 1
            scale = pattern_for(region, month)
            if ctype == "commercial":
                scale *= 2.5
            elif ctype == "agricultural":
                scale *= 4
            weather = 1 + 0.05 * np.sin(2 * np.pi * (t // 12) / 3) if 3 <= month <= 6 else 1
            kwh = scale * habit * weather * (1 + trend) ** (t / 12) * rng.lognormal(0, 0.12)
            peak = float(np.clip(subs[-1]["profile"][19:23].sum() + rng.normal(0, .015), 0, 1))
            rows.append((bid, t, month, round(float(kwh), 1), peak))
    readings = pd.DataFrame(rows, columns=["bill_id", "t", "month", "kwh", "peak_share"])
    return pd.DataFrame(subs).set_index("bill_id"), readings
