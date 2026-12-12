"""100% stocks, no bonds: the US part moves between 100% growth and a 50/50 growth/value mix by the Shiller ECY.

Value share of the US stocks = 50% x f, where f goes from 0 to 1 as ECY moves away from its median to date by `d`
percentage points (linear), in one of two directions:
  "dear":  more value as stocks get dearer (ECY below its median); all growth when ECY is at or above it
  "cheap": more value as stocks get cheaper (ECY above its median); all growth when ECY is at or below it
d = 0 means a switch: 50/50 as soon as ECY crosses its median. International stocks stay 30% (cap-weighted).
Same data, engine and plan settings as vg_switch.py (starting rate set for 2% run-out, reshuffled 1928-2025).
Outputs output/vg_switch/growth_to_5050*.csv
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path[:0] = [str(Path(__file__).resolve().parent)]
import vg_switch as vg  # noqa: E402

DS = (0, 1, 2, 3, 4)                        # percentage points of ECY from its median for the full shift


def vshare(direction, d, X):
    pts = X * 8.0                           # x is (ECY - median) / 8%, so x * 8 = points from the median
    away = -pts if direction == "dear" else pts
    f = (away > 0).astype(float) if d == 0 else np.clip(away / d, 0, 1)
    return 0.5 * f


def R_of(st, direction, d):
    v = vshare(direction, d, st.X["ecys"])
    return v * st.V + (1 - v) * st.G, v


def run(st):
    rows = []
    for name, R, v in (("All growth", st.G, 0.0), ("50/50 growth and value", 0.5 * st.V + 0.5 * st.G, 50.0),
                       ("Market (S&P 500)", st.S, np.nan)):
        rows.append({"rule": name, "direction": "-", "d": np.nan, "avg_value": v, **vg.score(st, R),
                     "ran_out_at_6.5": vg.score(st, R, 0.065)["ran_out"]})
    for direction in ("dear", "cheap"):
        for d in DS:
            R, v = R_of(st, direction, d)
            lab = (f"More value as stocks get {direction}er: " +
                   ("50/50 once ECY crosses its median" if d == 0 else f"50/50 when ECY is {d} points {'below' if direction == 'dear' else 'above'} its median"))
            rows.append({"rule": lab, "direction": direction, "d": d, "avg_value": v.mean() * 100, **vg.score(st, R),
                         "ran_out_at_6.5": vg.score(st, R, 0.065)["ran_out"]})
    return pd.DataFrame(rows)


def main():
    df = vg.frame()
    full = vg.boot(df)
    res = run(full)
    res.to_csv(vg.OUT / "growth_to_5050.csv", index=False)
    pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 80)
    print(res[["rule", "rate", "ce", "ran_out_at_6.5", "typ_1_10", "median_final", "avg_value"]].round(2).to_string(index=False))
    # split: pick the best rule (and best static: all growth or 50/50) on one half, test on the other
    halves = {"1928-1976": (1928, 1976), "1977-2025": (1977, 2025)}
    sets = {k: vg.boot(df, v) for k, v in halves.items()}
    out = []
    for fit, test in (("1928-1976", "1977-2025"), ("1977-2025", "1928-1976")):
        rf, rt = run(sets[fit]), run(sets[test])
        rules = rf[rf.direction != "-"].sort_values("ce", ascending=False).iloc[0]
        statics = rf[rf.rule.isin(["All growth", "50/50 growth and value"])].sort_values("ce", ascending=False).iloc[0]
        for kind, r in (("best ECY rule", rules), ("best fixed mix", statics)):
            t = rt[rt.rule == r.rule].iloc[0]
            out.append({"fit": fit, "test": test, "kind": kind, "rule": r.rule, "rate_in": r.rate, "ce_in": r.ce,
                        "rate_out": t.rate, "ce_out": t.ce})
        # also: each fixed direction/d on the test half, for robustness
        rt.assign(history=test).to_csv(vg.OUT / f"growth_to_5050_{test}.csv", index=False)
    sp = pd.DataFrame(out)
    sp.to_csv(vg.OUT / "growth_to_5050_split.csv", index=False)
    print(sp.round(2).to_string(index=False))
    for test in ("1928-1976", "1977-2025"):
        t = pd.read_csv(vg.OUT / f"growth_to_5050_{test}.csv")
        print(test, t[["rule", "rate", "ce"]].round(2).to_string(index=False))


if __name__ == "__main__":
    main()
