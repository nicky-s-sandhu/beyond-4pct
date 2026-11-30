"""Can the indicators on the ECY chart predict the S&P 500's real return? Out-of-sample tests of time-series models.

Target  y_t  = log real total return of the S&P composite, January t to January t+1 (and, second, the annualised
              log real return over the next 10 years)
Signals known in January t:
  ecy        Shiller excess CAPE yield               log_cape   log CAPE
  log_dy     log dividend yield                      gs10       10-year Treasury yield
  bill       T-bill return in year t-1               term       gs10 - bill
  real_bill  bill - inflation over year t-1          infl_1y    CPI inflation, Jan t-1 to Jan t
  infl_10y   annualised inflation, previous 10 years ret_1y     real return, Jan t-1 to Jan t (momentum)
  vol_1y     s.d. of the previous 12 monthly returns  d_ecy     change in ECY over the past year
Models, each refitted every year on data before t (expanding window; first forecast 1946):
  historical mean (benchmark), AR(1), one OLS regression per signal, all signals (OLS), the average of the
  one-signal forecasts (Rapach, Strauss and Zhou 2010), ridge and lasso (penalty chosen by time-series
  cross-validation inside the training data), gradient-boosted trees (shallow), and ECY with Campbell and
  Thompson's (2008) restrictions (slope sign fixed, forecast not below zero).
Scores: out-of-sample R^2 against the historical mean, Clark-West (2007) test p-value, share of years where the
forecast called the direction of returns relative to the historical mean correctly.
Usage: python3 scripts/predict_returns.py <path to datasets/s-and-p-500 data/data.csv>
Outputs output/predict/*
"""
from __future__ import annotations

import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.linear_model import LassoCV, LinearRegression, RidgeCV
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output" / "predict"
OUT.mkdir(parents=True, exist_ok=True)
SIGNALS = ["ecy", "log_cape", "log_dy", "gs10", "bill", "term", "real_bill", "infl_1y", "infl_10y", "ret_1y", "vol_1y", "d_ecy"]


def build(path):
    d = pd.read_csv(path, parse_dates=["Date"]).set_index("Date")
    d["Dividend"] = d["Dividend"].where(d["Dividend"].notna(), d["SP500"] * (d["Dividend"] / d["SP500"]).ffill())
    tr = (d["SP500"] + d["Dividend"] / 12) / d["SP500"].shift(1)
    cpi = d["Consumer Price Index"]
    real = tr / (cpi / cpi.shift(1)) - 1
    idx = (1 + real.fillna(0)).cumprod()
    jan = d.index.month == 1
    J = pd.DataFrame({"idx": idx[jan].values, "cpi": cpi[jan].values, "gs10": d["Long Interest Rate"][jan].values / 100,
                      "dy": (d["Dividend"] / d["SP500"])[jan].values}, index=d.index[jan].year)
    vol = real.rolling(12).std()[jan]
    J["vol_1y"] = vol.values * np.sqrt(12)
    sh = pd.read_csv(ROOT / "data/raw/shiller_annual.csv").set_index("year")["bills"]
    dam = pd.read_csv(ROOT / "data/raw/damodaran_returns.csv").set_index("year")["tbill_3m"] / 100
    bills = sh.combine_first(dam)
    ecy = pd.read_csv(ROOT / "data/raw/shiller_ecy_jan.csv").set_index("year")["ecy"]
    cape = pd.read_csv(ROOT / "data/raw/shiller_cape_jan.csv").set_index("year")["cape_jan"]
    X = pd.DataFrame(index=J.index)
    X["ecy"] = ecy
    X["log_cape"] = np.log(cape)
    X["log_dy"] = np.log(J["dy"])
    X["gs10"] = J["gs10"]
    X["bill"] = bills.reindex(bills.index.union(X.index)).shift(1).reindex(X.index)
    X["term"] = X["gs10"] - X["bill"]
    X["infl_1y"] = J["cpi"] / J["cpi"].shift(1) - 1
    X["real_bill"] = X["bill"] - X["infl_1y"]
    X["infl_10y"] = (J["cpi"] / J["cpi"].shift(10)) ** 0.1 - 1
    X["ret_1y"] = np.log(J["idx"] / J["idx"].shift(1))
    X["vol_1y"] = J["vol_1y"]
    X["d_ecy"] = X["ecy"] - X["ecy"].shift(1)
    y1 = np.log(J["idx"].shift(-1) / J["idx"]).rename("y1")                      # Jan t -> Jan t+1
    y10 = (np.log(J["idx"].shift(-10) / J["idx"]) / 10).rename("y10")
    return X, y1, y10


def clark_west(y, f_bench, f_model):
    e1, e2 = y - f_bench, y - f_model
    adj = e1 ** 2 - (e2 ** 2 - (f_bench - f_model) ** 2)
    t = adj.mean() / (adj.std(ddof=1) / np.sqrt(len(adj)))
    return 1 - stats.norm.cdf(t)


def models():
    tss = TimeSeriesSplit(n_splits=5)
    m = {"All signals (OLS)": lambda: make_pipeline(StandardScaler(), LinearRegression()),
         "Ridge (all signals)": lambda: make_pipeline(StandardScaler(), RidgeCV(alphas=np.logspace(-2, 4, 40), cv=tss)),
         "Lasso (all signals)": lambda: make_pipeline(StandardScaler(), LassoCV(cv=tss, alphas=40, max_iter=20000)),
         "Boosted trees (all signals)": lambda: GradientBoostingRegressor(n_estimators=150, max_depth=2, learning_rate=0.03,
                                                                            subsample=0.8, random_state=0)}
    return m


def oos(X, y, first=1946, train_gap=1, restrict_ecy=True):
    """Expanding-window forecasts. train_gap: target years needing h years to be known (10 for y10)."""
    data = X.join(y).dropna()
    yrs = [t for t in data.index if t >= first]
    F = {k: [] for k in ["Historical mean", "AR(1)"] + [f"{s} alone" for s in SIGNALS] + ["Average of one-signal forecasts"]
         + list(models()) + (["ECY, sign- and floor-restricted"] if restrict_ecy else [])}
    Y = []
    for t in yrs:
        tr = data.loc[:t - train_gap]
        tr = tr[tr.index >= 1882]
        xt = data.loc[[t], SIGNALS]
        Y.append(data.loc[t, y.name])
        F["Historical mean"].append(tr[y.name].mean())
        if train_gap == 1:
            yy = tr[y.name].values
            a = LinearRegression().fit(yy[:-1, None], yy[1:])
            F["AR(1)"].append(a.predict(np.array([[data.loc[t - 1, y.name]]]))[0] if t - 1 in data.index else np.nan)
        else:
            F["AR(1)"].append(np.nan)
        singles = []
        for s in SIGNALS:
            r = LinearRegression().fit(tr[[s]], tr[y.name])
            f = r.predict(xt[[s]])[0]
            F[f"{s} alone"].append(f)
            singles.append(f)
        F["Average of one-signal forecasts"].append(np.mean(singles))
        for k, mk in models().items():
            F[k].append(mk().fit(tr[SIGNALS], tr[y.name]).predict(xt)[0])
        if restrict_ecy:
            r = LinearRegression().fit(tr[["ecy"]], tr[y.name])
            f = r.predict(xt[["ecy"]])[0] if r.coef_[0] > 0 else tr[y.name].mean()
            F["ECY, sign- and floor-restricted"].append(max(f, 0.0))
    Y = np.array(Y)
    out = pd.DataFrame({k: v for k, v in F.items()}, index=yrs)
    out["actual"] = Y
    return out


def score(fc, start, end):
    f = fc.loc[start:end]
    y, hm = f["actual"].values, f["Historical mean"].values
    rows = []
    for k in fc.columns:
        if k in ("actual", "Historical mean") or f[k].isna().any():
            continue
        m = f[k].values
        r2 = 1 - ((y - m) ** 2).sum() / ((y - hm) ** 2).sum()
        rows.append({"model": k, "oos_r2_pct": r2 * 100, "clark_west_p": clark_west(y, hm, m),
                     "direction_hit_pct": np.mean(np.sign(y - hm) == np.sign(m - hm)) * 100})
    return pd.DataFrame(rows).sort_values("oos_r2_pct", ascending=False)


def main():
    X, y1, y10 = build(sys.argv[1])
    X.join(y1).join(y10).to_csv(OUT / "dataset.csv")
    log = []
    say = lambda *a: (print(*a, flush=True), log.append(" ".join(map(str, a))))
    # is the return series itself predictable from its own past?
    yy = y1.loc[1882:2025].dropna()
    ac = [yy.autocorr(k) for k in range(1, 11)]
    Q = len(yy) * (len(yy) + 2) * sum(a ** 2 / (len(yy) - k) for k, a in enumerate(ac, 1))
    say(f"Yearly real returns 1882-2025: autocorrelations lag1-3 {np.round(ac[:3], 2).tolist()}, Ljung-Box Q(10) p = {1 - stats.chi2.cdf(Q, 10):.2f}")
    # in-sample one-signal fits (full sample) for reference
    ins = []
    D = X.join(y1).loc[1882:2025].dropna()
    for s in SIGNALS:
        r = stats.linregress(D[s], D["y1"])
        ins.append({"signal": s, "in_sample_r2_pct": r.rvalue ** 2 * 100, "slope_t": r.slope / r.stderr})
    ins = pd.DataFrame(ins).sort_values("in_sample_r2_pct", ascending=False)
    ins.to_csv(OUT / "in_sample_1y.csv", index=False)
    say("In-sample, one signal at a time (1882-2025, next-year return):\n" + ins.round(2).to_string(index=False))

    fc1 = oos(X, y1)
    fc1.to_csv(OUT / "forecasts_1y.csv")
    for a, b in ((1946, 2025), (1976, 2025)):
        s = score(fc1, a, b)
        s.to_csv(OUT / f"oos_1y_{a}_{b}.csv", index=False)
        say(f"\nNEXT-YEAR return, out of sample {a}-{b} ({b - a + 1} years):\n" + s.round(2).to_string(index=False))

    fc10 = oos(X, y10, train_gap=10, restrict_ecy=True)
    fc10.to_csv(OUT / "forecasts_10y.csv")
    s = score(fc10, 1946, 2016)
    s.to_csv(OUT / "oos_10y_1946_2016.csv", index=False)
    say("\nNEXT-10-YEAR return (annualised), out of sample 1946-2016 start years (overlapping windows: p-values "
        "overstated):\n" + s.round(2).to_string(index=False))
    # current forecasts (Jan 2026) from models fitted on all data
    D1 = X.join(y1).loc[1882:].dropna()
    xt = X.loc[[2026], SIGNALS]
    cur = {"historical mean": D1["y1"].mean()}
    cur["ECY alone"] = LinearRegression().fit(D1[["ecy"]], D1["y1"]).predict(xt[["ecy"]])[0]
    have = [s for s in SIGNALS if xt[s].notna().all()]
    say("signals available for Jan 2026:", have)
    cur["average of one-signal"] = np.mean([LinearRegression().fit(D1[[s]], D1["y1"]).predict(xt[[s]])[0] for s in have])
    D10 = X.join(y10).loc[1882:].dropna()
    cur["10y: ECY alone"] = LinearRegression().fit(D10[["ecy"]], D10["y10"]).predict(xt[["ecy"]])[0]
    cur["10y: historical mean"] = D10["y10"].mean()
    say("\nJanuary 2026 forecasts (real, log, %):", {k: round((np.exp(v) - 1) * 100, 1) for k, v in cur.items()})
    (OUT / "log.txt").write_text("\n".join(log) + "\n")


if __name__ == "__main__":
    main()
