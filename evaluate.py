"""Reproduces every number in the thesis: python evaluate.py"""
import json

import numpy as np
from sklearn.metrics import (adjusted_rand_score, mean_absolute_error,
                             precision_recall_fscore_support)

from app import ai
from app.config import SUPPLY_COST, WEIGHTS, bill_amount
from app.data import generate

subs, readings = generate()
df = ai.build_features(subs, readings)
res = {"n": len(subs), "rows": len(readings)}

# 1) classes in the last year
year = df[df.t >= 24]
s = ai.score(year)
res["classes"] = s.cls.value_counts().to_dict()
res["residential_over_pattern"] = float((s.ratio.dropna() > 1).mean())

# 2) sensitivity of the class to the weights (each weight x U(0.5,1.5))
rng = np.random.default_rng(1)
agree = [float((ai.score(year, {k: v * rng.uniform(.5, 1.5) for k, v in WEIGHTS.items()}).cls == s.cls).mean())
         for _ in range(200)]
res["sensitivity"] = {"mean": np.mean(agree), "min": np.min(agree)}

# 3) forecasting, last 6 months held out (one month ahead)
fd = ai.forecast_frame(df)
model = ai.train_forecaster(fd, last_train_t=29)
test = fd[fd.t >= 30]
preds = {"naive_last_month": test.lag1, "seasonal_naive": test.lag12,
         "gradient_boosting": test.lag12 * np.exp(model.predict(test[ai.FEATURES]))}
res["forecast"] = {k: {"mae": mean_absolute_error(test.kwh, p),
                       "mape": float(np.mean(abs(test.kwh - p) / test.kwh) * 100)}
                   for k, p in preds.items()}

# 4) clustering
km, sil = ai.cluster_profiles(subs)
res["silhouette"] = sil
res["k"] = km.n_clusters
res["ari"] = adjusted_rand_score(subs.archetype, km.labels_)

# 5) anomaly detection with injected anomalies in the last 12 months
rd = readings.copy()
idx = rng.choice(rd.index[rd.t >= 24], size=int(0.03 * (rd.t >= 24).sum()), replace=False)
factor = np.where(rng.random(len(idx)) < .5, rng.uniform(1.8, 3, len(idx)), rng.uniform(.1, .5, len(idx)))
rd.loc[idx, "kwh"] *= factor
dfa = ai.build_features(subs, rd)
truth = dfa.index.isin(idx)
mask = (dfa.t >= 24).to_numpy()
methods = {"isolation_forest": ai.detect_anomalies(dfa, dfa.t < 24),
           "threshold_rule": abs(np.log(dfa.kwh / dfa.baseline)) > 0.5}
res["anomaly"] = {}
for name, flag in methods.items():
    p, r, f, _ = precision_recall_fscore_support(truth[mask], flag.to_numpy()[mask], average="binary")
    res["anomaly"][name] = dict(precision=p, recall=r, f1=f)

# 6) incentive policy on data with NO intervention: all payments go to natural variation
y = year[year.type == "residential"]
ours = np.array([ai.reward(k, b, p)["reward"] for k, b, p in zip(y.kwh, y.baseline, y.pattern)])
bills = np.array([bill_amount(k, p) for k, p in zip(y.kwh, y.pattern)])
flat_ok = (1 - y.kwh / y.baseline).to_numpy() >= 0.10
flat = np.where(flat_ok, 0.30 * bills, 0)
res["incentive"] = {
    "rows": len(y),
    "proposed": {"share_rewarded": float((ours > 0).mean()), "total": float(ours.sum())},
    "flat_30": {"share_rewarded": float(flat_ok.mean()), "total": float(flat.sum())},
}
print(json.dumps(res, ensure_ascii=False, indent=2, default=float))
with open("results.json", "w", encoding="utf-8") as fh:
    json.dump(res, fh, ensure_ascii=False, indent=2, default=float)

# 7) rolling-origin backtest and 80% interval coverage
from app.analytics import backtest  # noqa: E402

res["backtest"] = backtest(df)
print(json.dumps(res["backtest"], indent=2))
with open("results.json", "w", encoding="utf-8") as fh:
    json.dump(res, fh, ensure_ascii=False, indent=2, default=float)
