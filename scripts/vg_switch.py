"""100% stocks, switching the US part between a value index and a growth index by the Shiller ECY.

US growth: value-weighted return of the lowest-30% book-to-market stocks (Ken French, "Portfolios Formed on BE/ME",
value-weighted monthly returns to Aug 2026, via a GitHub copy), compounded by calendar year. Tracks VUG closely
(2005-2025 yearly correlation 0.995).
US value (index-fund-like): 0.25 x highest-30% + 0.75 x middle-40% book-to-market portfolios, the mix whose yearly
gap over growth best tracked VTV minus VUG in 2005-2025 (correlation 0.95, mean gap 0.1 point). VTV holds the cheaper
half of large caps, so it is a milder value tilt than the academic "high book-to-market" portfolio.
US deep value: the highest-30% portfolio alone (a check: a strong value fund).
International stocks stay 30%, cap-weighted. Value share each January = clip(c + k_cheap*max(x,0) + k_dear*min(x,0), 0, 1),
x = Shiller ECY vs its median to date. Recommended plan's spending settings, starting rate re-solved for 2% run-out
on reshuffled 1928-2025 history. Outputs output/vg_switch/*.
Usage: python3 scripts/vg_switch.py <path to French Portfolios_Formed_on_BE-ME csv (';'-separated monthly copy)>
"""
from __future__ import annotations

import itertools
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts"), str(ROOT)]
from bengen import alt, stockrule as sr  # noqa: E402
import valuation_best as vb  # noqa: E402
import etf_tests as et  # noqa: E402

OUT = ROOT / "output" / "vg_switch"
OUT.mkdir(parents=True, exist_ok=True)


def build(path):
    m = pd.read_csv(path, sep=";", index_col=0)
    m.index = m.index.astype(int)
    m = m.replace([-99.99, -999], np.nan) / 100
    y = m.index // 100
    n = pd.Series(y).value_counts()
    ann = (1 + m).groupby(y).prod() - 1
    ann = ann[ann.index.isin(n[n == 12].index)]
    out = pd.DataFrame({"growth": ann["Lo 30"], "value": 0.25 * ann["Hi 30"] + 0.75 * ann["Med 40"],
                        "deep_value": ann["Hi 30"]})
    out.index.name = "year"
    out.to_csv(ROOT / "data/raw/us_value_growth.csv", float_format="%.6f")


def frame():
    df = vb.frame("plan")
    vg = pd.read_csv(ROOT / "data/raw/us_value_growth.csv").set_index("year")
    for k in ("growth", "value", "deep_value"):
        df[f"S_{k}"] = (1 - vb.INTL) * vg[k].reindex(df.index) + vb.INTL * df["intl"]
    return df


class Set(vb.Set):
    def __init__(self, df, idx):
        super().__init__(df, idx)
        self.G, self.V, self.DV = (df[f"S_{k}"].values[idx] for k in ("growth", "value", "deep_value"))


def boot(df, years=None):
    d = df if years is None else df.loc[years[0]:years[1]]
    return Set(d, alt.bootstrap_index(len(d), vb.N, 30, vb.BLOCK, vb.SEED))


def vshare(c, kc, kd, X):
    return np.clip(c + kc * np.maximum(X, 0) + kd * np.minimum(X, 0), 0, 1)


def R_of(st, c, kc, kd, deep=False, W=None):
    v = vshare(c, kc, kd, st.X["ecys"])
    S = v * (st.DV if deep else st.V) + (1 - v) * st.G
    return (S if W is None else W * S + (1 - W) * st.B), v


def score(st, R, rate=None):
    return et.evaluate(et.P0, R, st, rate)


GRID = [(c, kc, kd) for c, kc, kd in itertools.product((0, 0.25, 0.5, 0.75, 1), (-4, -2, -1, 0, 1, 2, 4),
                                                        (-4, -2, -1, 0, 1, 2, 4)) if not (kc == 0 and kd == 0)]


def search(st, deep=False, W=None):
    rows = []
    for c, kc, kd in GRID:
        R, v = R_of(st, c, kc, kd, deep, W)
        rows.append({"c": c, "k_cheap": kc, "k_dear": kd, "avg_value": v.mean() * 100, **score(st, R)})
    return pd.DataFrame(rows).sort_values("ce", ascending=False).reset_index(drop=True)


def label(r):
    direction = ("more value when dear" if r.k_dear < 0 else "more growth when dear" if r.k_dear > 0 else "") + \
                (" / more value when cheap" if r.k_cheap > 0 else " / more growth when cheap" if r.k_cheap < 0 else "")
    return f"{r.c:.0%} value normally ({direction.strip(' /')}; k {r.k_cheap:+g}/{r.k_dear:+g})"


def main():
    if len(sys.argv) > 1:
        build(sys.argv[1])
    df = frame()
    log = []
    say = lambda *a: (print(*a, flush=True), log.append(" ".join(map(str, a))))
    h = df.loc[1928:2025]
    spread = (h["S_value"] - h["S_growth"]) / (1 - vb.INTL)
    dspread = (h["S_deep_value"] - h["S_growth"]) / (1 - vb.INTL)
    x = h["x_ecys"]
    say("corr(ECY signal, value-growth same year): index", round(x.corr(spread), 3), "deep", round(x.corr(dspread), 3))
    buckets = []
    for lab, msk in (("ECY well below median (stocks dear)", x < -0.15), ("near median", x.abs() <= 0.15),
                     ("well above median (stocks cheap)", x > 0.15)):
        buckets.append({"ecy": lab, "years": int(msk.sum()), "value_minus_growth": spread[msk].mean() * 100,
                        "deep_value_minus_growth": dspread[msk].mean() * 100})
    for (a, b) in ((1928, 1960), (1961, 1994), (1995, 2010), (2011, 2025)):
        xx, s = x.loc[a:b], spread.loc[a:b]
        buckets.append({"ecy": f"{a}-{b}: dear years (x<0) vs other", "years": int((xx < 0).sum()),
                        "value_minus_growth": s[xx < 0].mean() * 100, "deep_value_minus_growth": s[xx >= 0].mean() * 100})
    bk = pd.DataFrame(buckets)
    bk.to_csv(OUT / "spread_by_ecy.csv", index=False)
    say(bk.round(2).to_string(index=False))
    geo = lambda s: ((1 + s).prod() ** (1 / len(s)) - 1) * 100
    say("US 1928-2025 geometric: market", round(geo(h["stocks"]), 2),
        "growth", round(geo((h["S_growth"] - vb.INTL * h["intl"]) / (1 - vb.INTL)), 2),
        "value (index)", round(geo((h["S_value"] - vb.INTL * h["intl"]) / (1 - vb.INTL)), 2),
        "deep value", round(geo((h["S_deep_value"] - vb.INTL * h["intl"]) / (1 - vb.INTL)), 2))

    full = boot(df)
    rows = []
    def add(name, R, avg_v):
        rows.append({"portfolio": name, "avg_value": avg_v, **score(full, R), "ran_out_at_6.5": score(full, R, 0.065)["ran_out"]})
    add("Market (cap-weighted S&P 500)", full.S, np.nan)
    add("All growth", full.G, 0)
    add("All value (index-like)", full.V, 100)
    add("50/50 value and growth", 0.5 * full.V + 0.5 * full.G, 50)
    add("All deep value", full.DV, 100)
    res = search(full)
    res.to_csv(OUT / "search.csv", index=False)
    picks = {"Best switch (any direction)": res.iloc[0],
             "Best 'more value when stocks are dear'": res[(res.k_dear < 0) & (res.k_cheap <= 0)].iloc[0],
             "Best 'more value when stocks are cheap'": res[(res.k_cheap > 0) & (res.k_dear >= 0)].iloc[0]}
    for tag, r in picks.items():
        R, v = R_of(full, r.c, r.k_cheap, r.k_dear)
        add(f"{tag}: {label(r)}", R, v.mean() * 100)
    W = sr.shares(et.ECY, full.X["ecys"])
    add("Fixed 80% stocks, market (plan)", 0.8 * full.S + 0.2 * full.B, np.nan)
    add("ECY stock/bond rule, market stocks", W * full.S + (1 - W) * full.B, np.nan)
    rc = search(full, W=W).iloc[0]
    R, v = R_of(full, rc.c, rc.k_cheap, rc.k_dear, W=W)
    add(f"ECY stock/bond rule + best value/growth switch: {label(rc)}", R, v.mean() * 100)
    for vv, nm in ((full.V, "value"), (0.5 * full.V + 0.5 * full.G, "50/50 value-growth")):
        add(f"ECY stock/bond rule, all {nm} stocks", W * vv + (1 - W) * full.B, np.nan)
    tab = pd.DataFrame(rows)
    tab.to_csv(OUT / "comparison.csv", index=False)
    pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 95)
    say(tab[["portfolio", "rate", "ce", "ran_out_at_6.5", "typ_1_10", "median_final", "avg_value"]].round(2).to_string(index=False))

    # deep value check
    rd = search(full, deep=True)
    Rd, vd = R_of(full, rd.iloc[0].c, rd.iloc[0].k_cheap, rd.iloc[0].k_dear, deep=True)
    say("Deep value: best switch", label(rd.iloc[0]), {k: round(v, 2) for k, v in score(full, Rd).items() if k in ("rate", "ce")},
        "| all deep value", {k: round(v, 2) for k, v in score(full, full.DV).items() if k in ("rate", "ce")})

    # split sample: choose on one half, test on the other; against the better static mix (all growth / 50-50 / all value)
    halves = {"1928-1976": (1928, 1976), "1977-2025": (1977, 2025)}
    sets = {k: boot(df, v) for k, v in halves.items()}
    split = []
    for fit, test in (("1928-1976", "1977-2025"), ("1977-2025", "1928-1976")):
        f, t = sets[fit], sets[test]
        r = search(f).iloc[0]
        statics = {"all growth": (f.G, t.G), "50/50": (0.5 * f.V + 0.5 * f.G, 0.5 * t.V + 0.5 * t.G), "all value": (f.V, t.V)}
        best_static = max(statics, key=lambda k: score(f, statics[k][0])["ce"])
        Rs, _ = R_of(t, r.c, r.k_cheap, r.k_dear)
        o_sw, o_st = score(t, Rs), score(t, statics[best_static][1])
        split.append({"fit": fit, "test": test, "switch": label(r), "static": best_static,
                      "switch_rate_out": o_sw["rate"], "switch_ce_out": o_sw["ce"],
                      "static_rate_out": o_st["rate"], "static_ce_out": o_st["ce"]})
        say(f"split {fit}->{test}: {label(r)} out {o_sw['rate']:.2f}/{o_sw['ce']:.2f} vs {best_static} {o_st['rate']:.2f}/{o_st['ce']:.2f}")
    pd.DataFrame(split).to_csv(OUT / "split.csv", index=False)
    (OUT / "log.txt").write_text("\n".join(log) + "\n")


if __name__ == "__main__":
    main()
