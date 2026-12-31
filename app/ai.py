"""Scoring (transparent rule), forecasting, clustering, anomaly detection, incentives."""
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.ensemble import HistGradientBoostingRegressor, IsolationForest
from sklearn.metrics import silhouette_score

from .config import (REGIONS, SUPPLY_COST, WEIGHTS, bill_amount, pattern_for)

GOOD, NORMAL, HEAVY = "خوش‌مصرف", "معمولی", "پرمصرف (بدمصرف)"


def build_features(subs, readings):
    df = readings.join(subs[["type", "region"]], on="bill_id").sort_values(["bill_id", "t"])
    g = df.groupby("bill_id")["kwh"]
    df["lag1"], df["lag12"] = g.shift(1), g.shift(12)
    median = df.groupby(["type", "region", "t"])["kwh"].median()
    key = pd.MultiIndex.from_frame(df[["type", "region", "t"]])
    df["peer_median"] = median.reindex(key).to_numpy()
    prev = pd.MultiIndex.from_arrays([df["type"], df["region"], df["t"] - 12])
    # peers' year-on-year change removes the effect of weather common to everyone
    df["weather_factor"] = df["peer_median"] / median.reindex(prev).to_numpy()
    df["baseline"] = df["lag12"] * df["weather_factor"]
    df["peer_pct"] = df.groupby(["type", "region", "t"])["kwh"].rank(pct=True)
    df["pattern"] = [pattern_for(r, m, c) for r, m, c in zip(df.region, df.month, df.type)]
    df["pattern"] = df["pattern"].astype(float)
    return df


def score(df, weights=WEIGHTS):
    """Return the 0..100 sub-scores, total score and class for every row."""
    ratio = df.kwh / df.pattern                     # NaN for types without a pattern
    parts = pd.DataFrame(index=df.index)
    parts["pattern"] = np.interp(ratio, [0.7, 1.0, 2.0], [100, 70, 0])
    parts.loc[ratio.isna(), "pattern"] = np.nan
    change = 1 - df.kwh / df.baseline
    parts["improvement"] = (50 + 250 * change).clip(0, 100)
    parts["peak"] = np.interp(df.peak_share, [0.15, 0.35], [100, 0])
    parts["peer"] = 100 * (1 - df.peer_pct)
    w = pd.Series(weights)
    available = parts.notna() * w                   # missing parts: re-normalise weights
    total = (parts.fillna(0) * w).sum(axis=1) / available.sum(axis=1)
    cls = np.select([(ratio > 1.5) | (total < 40), (total >= 70) & ~(ratio > 1.0)],
                    [HEAVY, GOOD], NORMAL)
    return parts.assign(score=total.round(1), cls=cls, ratio=ratio)


# ---------- forecasting ----------
FEATURES = ["lag1_rel", "month", "region_id", "type_id", "season_step"]


def forecast_frame(df):
    """Target: log(kwh / same month last year). Uses only past information."""
    d = df.copy()
    d["region_id"] = d.region.map({r: i for i, r in enumerate(REGIONS)})
    d["type_id"] = d.type.astype("category").cat.codes
    g = d.groupby("bill_id")["kwh"]
    d["lag13"] = g.shift(13)
    d["lag1_rel"] = np.log(d.lag1 / d.lag13)        # recent year-on-year change
    d["season_step"] = np.log(d.lag12 / d.lag13)
    d["y"] = np.log(d.kwh / d.lag12)
    return d.dropna(subset=["y", "lag1_rel"])


def train_forecaster(d, last_train_t):
    train = d[d.t <= last_train_t]
    model = HistGradientBoostingRegressor(max_depth=3, learning_rate=0.05,
                                          max_iter=200, random_state=0)
    return model.fit(train[FEATURES], train.y)


def forecast_next(model, df, bill_id):
    h = df[df.bill_id == bill_id].sort_values("t")
    k = h.kwh.to_numpy()
    last = h.iloc[-1]
    month = int(last.month) % 12 + 1
    x = pd.DataFrame([[np.log(k[-1] / k[-13]), month, REGIONS.index(last.region),
                       {"agricultural": 0, "commercial": 1, "residential": 2}[last.type],
                       np.log(k[-12] / k[-13])]], columns=FEATURES)
    return float(k[-12] * np.exp(model.predict(x)[0])), month


# ---------- load-shape clustering ----------
def cluster_profiles(subs, k_range=range(2, 8)):
    X = np.vstack(subs.profile.to_numpy())
    results = {}
    for k in k_range:
        km = KMeans(k, n_init=10, random_state=0).fit(X)
        results[k] = (silhouette_score(X, km.labels_), km)
    best = max(results, key=lambda k: results[k][0])
    return results[best][1], {k: float(v[0]) for k, v in results.items()}


# ---------- anomaly detection ----------
def anomaly_features(df):
    return pd.DataFrame({
        "vs_baseline": np.log(df.kwh / df.baseline),
        "vs_last": np.log(df.kwh / df.lag1),
    }, index=df.index)


def detect_anomalies(df, train_mask, contamination=0.03):
    X = anomaly_features(df)
    model = IsolationForest(n_estimators=200, contamination=contamination, random_state=0)
    model.fit(X[train_mask].dropna())
    flag = pd.Series(False, index=df.index)
    ok = X.notna().all(axis=1)
    flag[ok] = model.predict(X[ok]) == -1
    return flag


# ---------- incentive ----------
MIN_SAVING = 0.05      # below this the change is treated as noise
BILL_CAP = 0.30        # at most 30% of the bill
SHARE = 0.50           # share of the avoided cost returned to the subscriber


def target_reduction(ratio):
    """Personal target: heavier users are asked for more."""
    if ratio is None or np.isnan(ratio):
        return 0.10
    return float(np.interp(ratio, [0.7, 1.0, 2.0], [0.05, 0.10, 0.20]))


def reward(kwh, baseline, pattern, anomaly=False):
    """Reward in toman, never more than SHARE of the utility's net avoided cost."""
    pattern = None if pattern is None or np.isnan(pattern) else pattern
    ratio = None if pattern is None else kwh / pattern
    out = {"target": target_reduction(ratio), "reward": 0.0, "saved_kwh": 0.0, "reason": ""}
    if anomaly:
        out["reason"] = "مصرف غیرعادی؛ ابتدا کنتور بررسی شود"
        return out
    if not np.isfinite(baseline) or baseline <= 0 or kwh < 30:
        out["reason"] = "سابقه یا مصرف کافی وجود ندارد"
        return out
    saved = baseline - kwh
    frac = saved / baseline
    if frac < MIN_SAVING:
        out["reason"] = "صرفه‌جویی معنادار ثبت نشده است"
        return out
    bill = bill_amount(kwh, pattern)
    # net gain of the utility = cost avoided - revenue lost
    net = SUPPLY_COST * saved - (bill_amount(baseline, pattern) - bill)
    progress = min(1.0, frac / out["target"])
    out["reward"] = round(float(max(0.0, min(SHARE * net * progress, BILL_CAP * bill))))
    out["saved_kwh"] = round(float(saved), 1)
    out["reason"] = "پاداش بر اساس صرفه‌جویی تأییدشده" if out["reward"] else \
        "کاهش قبض خود بیشتر از سود شبکه است"
    return out


def is_anomaly(kwh, baseline) -> bool:
    """The threshold rule that beat Isolation Forest in evaluate.py."""
    return bool(np.isfinite(baseline) and baseline > 0 and kwh > 0
                and abs(np.log(kwh / baseline)) > 0.5)
