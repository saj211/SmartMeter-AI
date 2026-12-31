"""Explanations, seasonal analysis, forecast intervals, backtests, recommendations."""
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from . import ai
from .config import PEAK_HOURS, bill_amount, pattern_for

SEASONS = ["بهار", "تابستان", "پاییز", "زمستان"]


def explain_anomaly(h):
    """Evidence for the latest month. It describes the deviation, not its physical cause."""
    last, prev = h.iloc[-1], h.iloc[-2]
    flagged = ai.is_anomaly(last.kwh, last.baseline)
    pct = lambda ref: round(float((last.kwh / ref - 1) * 100), 1)
    evidence = [
        {"name": "خط مبنا (پارسال، تعدیل‌شده)", "reference": round(float(last.baseline), 1), "change": pct(last.baseline)},
        {"name": "همین ماه در سال قبل", "reference": round(float(last.lag12), 1), "change": pct(last.lag12)},
        {"name": "ماه قبل", "reference": round(float(prev.kwh), 1), "change": pct(prev.kwh)},
        {"name": "میانه‌ی مشترکان مشابه", "reference": round(float(last.peer_median), 1), "change": pct(last.peer_median)},
    ]
    change = evidence[0]["change"]
    if not flagged:
        summary = "مصرف این ماه در محدوده‌ی معمول خود شماست."
    elif change > 0:
        summary = (f"مصرف {change:.0f}٪ بالاتر از انتظار است. وسیله‌ی تازه، حضور بیشتر، "
                   "خرابی یا نشت جریان را بررسی کنید.")
    else:
        summary = (f"مصرف {-change:.0f}٪ پایین‌تر از انتظار است. خالی بودن محل یا درستی کنتور "
                   "را بررسی کنید.")
    return {"flagged": flagged, "rule": "اختلاف لگاریتمی با خط مبنا بیش از ۰٫۵",
            "summary": summary, "evidence": evidence}


def seasonal(h):
    d = h.assign(season=(h.month - 1) // 3, year=1402 + h.t // 12)
    table = d.groupby(["year", "season"]).kwh.sum().unstack()
    return {"seasons": SEASONS,
            "years": [{"year": int(y), "kwh": [round(float(v), 1) for v in row]}
                      for y, row in table.iterrows()]}


class Forecaster:
    """Median model plus 10%/90% quantile models for a range."""

    def __init__(self, frame, last_train_t):
        train = frame[frame.t <= last_train_t]
        self.models = {
            q: HistGradientBoostingRegressor(loss="quantile", quantile=q, max_depth=3,
                                             learning_rate=0.05, max_iter=200, random_state=0)
            .fit(train[ai.FEATURES], train.y) for q in (0.1, 0.9)}

    def interval(self, x):
        return self.models[0.1].predict(x), self.models[0.9].predict(x)


def backtest(df, folds=(17, 23, 29), horizon=6):
    """Rolling origin: train up to t, test the next `horizon` months, one step ahead."""
    frame = ai.forecast_frame(df)
    results, pooled = [], []
    for last in folds:
        model = ai.train_forecaster(frame, last)
        band = Forecaster(frame, last)
        test = frame[(frame.t > last) & (frame.t <= last + horizon)].copy()
        test["pred"] = test.lag12 * np.exp(model.predict(test[ai.FEATURES]))
        low, high = band.interval(test[ai.FEATURES])
        test["covered"] = (test.kwh >= test.lag12 * np.exp(low)) & (test.kwh <= test.lag12 * np.exp(high))
        mape = lambda p: float(np.mean(abs(test.kwh - p) / test.kwh) * 100)
        results.append({"train_months": last + 1, "model_mape": mape(test.pred),
                        "seasonal_naive_mape": mape(test.lag12),
                        "coverage80": float(test.covered.mean() * 100)})
        pooled.append(test)
    all_tests = pd.concat(pooled)
    ape = abs(all_tests.kwh - all_tests.pred) / all_tests.kwh * 100
    return {"folds": results,
            "by_type": ape.groupby(all_tests.type).mean().round(2).to_dict(),
            "by_region": ape.groupby(all_tests.region).mean().round(2).to_dict()}


def recommendations(sub_type, region, month, kwh, profile):
    """Ranked by estimated monthly saving. The shares are stated assumptions, not measurements."""
    pattern = pattern_for(region, month, sub_type)
    now = bill_amount(kwh, pattern)
    out = []

    def add(title, saved_kwh, basis):
        out.append({"title": title, "kwh": round(float(saved_kwh), 1),
                    "toman": int(round(now - bill_amount(kwh - saved_kwh, pattern))), "basis": basis})

    night = sum(profile[1:6]) / 5
    add("وسایل آماده‌به‌کار را از برق بکشید", 0.3 * night * 24 * kwh * 0.5,
        "فرض: ۱۵٪ بار پایه‌ی نیمه‌شب قابل حذف است")
    if month in (3, 4, 5, 6):
        add("دمای کولر را یک تا دو درجه بالاتر بگذارید", 0.07 * kwh, "فرض: ۷٪ مصرف ماه گرم")
    else:
        add("روشنایی پرمصرف را با LED جایگزین کنید", 0.04 * kwh, "فرض: ۴٪ مصرف ماهانه")
    peak = sum(profile[h] for h in PEAK_HOURS)
    if peak > 0.17:
        out.append({"title": "لباسشویی و ظرفشویی را بیرون از ساعت ۱۹ تا ۲۳ روشن کنید", "kwh": 0,
                    "toman": 0, "basis": f"{peak:.0%} مصرف شما در ساعت اوج است؛ امتیاز را بهتر می‌کند"})
    return sorted(out, key=lambda r: -r["kwh"])
