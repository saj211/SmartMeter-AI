"""Tariff and consumption-pattern settings.

Simplified values for 1405 taken from public news/blog pages, NOT from the official
Tavanir notice. Verify before any real use. Fuel cost, taxes and fees are excluded.
"""
SUPPLY_COST = 1325.6                      # toman/kWh (13,256 rial)
HOT_MONTHS = {3, 4, 5, 6}                 # Khordad..Shahrivar
REGIONS = ["normal", "hot1", "hot2", "hot3", "hot4"]
REGION_FA = {"normal": "عادی", "hot1": "گرمسیر ۱", "hot2": "گرمسیر ۲",
             "hot3": "گرمسیر ۳", "hot4": "گرمسیر ۴"}
TYPE_FA = {"residential": "خانگی", "commercial": "تجاری", "agricultural": "کشاورزی"}
HOT_PATTERN = {"normal": 300, "hot2": 1500, "hot3": 600, "hot4": 450}
PEAK_HOURS = range(19, 23)                # assumption, configurable

WEIGHTS = {"pattern": 0.40, "improvement": 0.25, "peak": 0.20, "peer": 0.15}


def pattern_for(region: str, month: int, ctype: str = "residential"):
    """Monthly pattern in kWh (Jalali month 1..12). None if no pattern is modelled."""
    if ctype != "residential":
        return None
    if region == "hot1":
        if month <= 6:
            return 2500
        return 2000 if month <= 9 else 300
    return HOT_PATTERN[region] if month in HOT_MONTHS else 200


def bill_amount(kwh: float, pattern) -> float:
    """Stepped bill in toman (simplified)."""
    if pattern is None:
        return kwh * SUPPLY_COST
    half = pattern / 2
    tiers = [(half, 0.146), (pattern, 0.17), (1.5 * pattern, 1.5),
             (2.5 * pattern, 2.5), (float("inf"), 5.0)]
    total, low = 0.0, 0.0
    for high, factor in tiers:
        if kwh > low:
            total += (min(kwh, high) - low) * factor * SUPPLY_COST
        low = high
    return total
