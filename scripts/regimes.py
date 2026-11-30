"""Is the market record stationary? Tests for regime changes in US stock risk, returns, the stock-bond relationship,
and the ECY signal, and what they mean for the withdrawal plan.

Data
  monthly: S&P composite price, dividends and CPI, Jan 1871 - Nov 2026 (Shiller's data via github.com/datasets/s-and-p-500,
           path given as argv[1]); dividends after the last reported month carried forward at the last yield
  annual:  the study's 1928-2025 series (Damodaran stocks/bonds/bills, CPI) and Shiller's 1871-2022 annual file
Tests
  1. volatility, crash depth and fat tails by era; Brown-Forsythe test for equal variance across eras
  2. variance change points: binary segmentation with the kappa-2 statistic of Sanso, Arago and Carrion (2004)
     (an Inclan-Tiao CUSUM-of-squares test made robust to fat tails and volatility clustering), 5% critical value 1.405
  3. mean real returns by era (Welch t-tests)
  4. stock-bond correlation and inflation volatility by era
  5. does ECY predict the next 10 years' stock-minus-bond return equally well in each era?
  6. the plan's safe starting rate when reshuffled history is drawn only from each era
Outputs output/regimes/*
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts"), str(ROOT)]
OUT = ROOT / "output" / "regimes"
OUT.mkdir(parents=True, exist_ok=True)

ERAS = [("1871-1913 (no Fed)", 1871, 1913), ("1914-1933 (early Fed, pre-New Deal)", 1914, 1933),
        ("1934-1949 (New Deal, war)", 1934, 1949), ("1950-1979", 1950, 1979), ("1980-1999", 1980, 1999),
        ("2000-2026", 2000, 2026)]


def monthly(path):
    d = pd.read_csv(path, parse_dates=["Date"]).set_index("Date")
    d["Dividend"] = d["Dividend"].where(d["Dividend"].notna(), d["SP500"] * (d["Dividend"] / d["SP500"]).ffill())
    tr = (d["SP500"] + d["Dividend"] / 12) / d["SP500"].shift(1)
    real = tr / (d["Consumer Price Index"] / d["Consumer Price Index"].shift(1)) - 1
    return pd.DataFrame({"r": real, "price_real": d["Real Price"]}).dropna()


def max_drawdown(r):
    w = (1 + r).cumprod()
    return (w / w.cummax() - 1).min()


def kappa2_breaks(r, min_seg=60, crit=1.405):
    """Binary segmentation for variance breaks with the Sanso-Arago-Carrion kappa-2 statistic."""
    x = (r - r.mean()).values
    def stat(a):
        e = a ** 2
        T = len(e)
        if T < 2 * min_seg:
            return 0, None
        C = np.cumsum(e)
        k = np.arange(1, T + 1)
        G = C - k / T * C[-1]
        u = e - e.mean()
        L = int(4 * (T / 100) ** 0.25)                      # Bartlett long-run variance of the squared returns
        w2 = u @ u / T + 2 * sum((1 - l / (L + 1)) * (u[l:] @ u[:-l]) / T for l in range(1, L + 1))
        B = np.abs(G) / np.sqrt(T * w2)
        B[:min_seg] = 0
        B[T - min_seg:] = 0
        j = int(B.argmax())
        return B[j], j + 1
    breaks = []
    def seg(lo, hi):
        s, j = stat(x[lo:hi])
        if j is not None and s > crit:
            breaks.append(lo + j)
            seg(lo, lo + j)
            seg(lo + j, hi)
    seg(0, len(x))
    return sorted(r.index[b] for b in breaks)


def main():
    log = []
    say = lambda *a: (print(*a, flush=True), log.append(" ".join(map(str, a))))
    m = monthly(sys.argv[1])
    say(f"Monthly real total returns {m.index[0]:%b %Y} - {m.index[-1]:%b %Y}, {len(m)} months")

    # 1. risk by era
    rows = []
    for name, a, b in ERAS:
        r = m["r"].loc[str(a):str(b)]
        ann = (1 + r).groupby(r.index.year).prod() - 1
        rows.append({"era": name, "months": len(r), "vol_annualised": r.std() * np.sqrt(12) * 100,
                     "worst_month": r.min() * 100, "months_beyond_10pct": (r.abs() > 0.10).mean() * 100,
                     "excess_kurtosis": stats.kurtosis(r), "max_drawdown": max_drawdown(r) * 100,
                     "mean_real_return": ((1 + r).prod() ** (12 / len(r)) - 1) * 100,
                     "worst_year": ann.min() * 100})
    risk = pd.DataFrame(rows)
    risk.to_csv(OUT / "risk_by_era.csv", index=False)
    say(risk.round(2).to_string())
    groups = [m["r"].loc[str(a):str(b)].values for _, a, b in ERAS]
    say("Brown-Forsythe, equal variance in all eras: p =", f"{stats.levene(*groups, center='median').pvalue:.2g}")
    pre, post = m["r"].loc[:"1933"], m["r"].loc["1950":]
    say("Brown-Forsythe, 1871-1933 vs 1950-2026: p =", f"{stats.levene(pre, post, center='median').pvalue:.2g}",
        f"(vol {pre.std() * np.sqrt(12) * 100:.1f}% vs {post.std() * np.sqrt(12) * 100:.1f}%)")
    pre2 = m["r"].loc[:"1913"]
    say("Brown-Forsythe, 1871-1913 vs 1950-2026: p =", f"{stats.levene(pre2, post, center='median').pvalue:.2g}",
        f"(vol {pre2.std() * np.sqrt(12) * 100:.1f}% vs {post.std() * np.sqrt(12) * 100:.1f}%)")
    # rolling 10-year volatility
    roll = (m["r"].rolling(120).std() * np.sqrt(12) * 100).rename("vol10")
    roll.to_csv(OUT / "rolling_vol.csv")

    # 2. variance change points
    br = kappa2_breaks(m["r"])
    segs, edges = [], [m.index[0]] + br + [m.index[-1] + pd.offsets.MonthBegin(1)]
    for s, e in zip(edges[:-1], edges[1:]):
        r = m["r"].loc[s:e - pd.offsets.Day(1)]
        segs.append({"from": f"{s:%Y-%m}", "to": f"{(e - pd.offsets.MonthBegin(1)):%Y-%m}",
                     "vol_annualised": r.std() * np.sqrt(12) * 100})
    segs = pd.DataFrame(segs)
    segs.to_csv(OUT / "variance_breaks.csv", index=False)
    say("Variance regimes found (kappa-2, 5%):\n" + segs.round(1).to_string())

    # 3. mean real returns
    ann = (1 + m["r"]).groupby(m.index.year).prod() - 1
    ann = ann.loc[1871:2025]
    for lab, a, b in (("1871-1933", 1871, 1933), ("1871-1913", 1871, 1913)):
        x, y = ann.loc[a:b], ann.loc[1950:2025]
        t = stats.ttest_ind(x, y, equal_var=False)
        say(f"Mean real return {lab} {x.mean() * 100:.1f}% vs 1950-2025 {y.mean() * 100:.1f}%: Welch p = {t.pvalue:.2f}")

    # 4. stock-bond correlation and inflation
    from bengen import data
    d = data.load(intl_series="intl")
    rs, rb = (1 + d["stocks"]) / (1 + d["inflation"]) - 1, (1 + d["bonds"]) / (1 + d["inflation"]) - 1
    cor = rs.rolling(20).corr(rb).rename("stock_bond_corr_20y")
    infl = (d["inflation"].rolling(20).std() * 100).rename("inflation_vol_20y")
    pd.concat([cor, infl], axis=1).to_csv(OUT / "stock_bond.csv")
    for a, b in ((1928, 1949), (1950, 1979), (1980, 1999), (2000, 2025)):
        say(f"{a}-{b}: stock-bond correlation (real) {rs.loc[a:b].corr(rb.loc[a:b]):+.2f}, "
            f"inflation s.d. {d['inflation'].loc[a:b].std() * 100:.1f} pts, bonds' worst real year {rb.loc[a:b].min() * 100:.0f}%")

    # 5. ECY predictive power by era
    sh = pd.read_csv(ROOT / "data/raw/shiller_annual.csv").set_index("year")
    ecy = pd.read_csv(ROOT / "data/raw/shiller_ecy_jan.csv").set_index("year")["ecy"]
    ex = np.log1p(sh["real_stocks"]) - np.log1p(sh["real_bonds"])
    fwd10 = ex[::-1].rolling(10).sum()[::-1] / 10                      # years y..y+9, annualised log excess
    fwd10 = fwd10.where(fwd10.index <= sh.index.max() - 9)
    pr = []
    for a, b in ((1881, 1945), (1946, 1985), (1986, 2013), (1881, 2013)):
        x, y = ecy.loc[a:b], fwd10.loc[a:b]
        ok = x.notna() & y.notna()
        sl = np.polyfit(x[ok], y[ok], 1)[0]
        pr.append({"start_years": f"{a}-{b}", "n": int(ok.sum()), "corr": np.corrcoef(x[ok], y[ok])[0, 1], "slope": sl})
    pr = pd.DataFrame(pr)
    pr.to_csv(OUT / "ecy_by_era.csv", index=False)
    say("ECY vs next-10-year stock-minus-bond return, by era of start year:\n" + pr.round(2).to_string())

    # 6. the plan on each era's history
    import valuation_best as vb
    from bengen import stockrule as sr
    df = vb.frame("plan")
    plan = []
    for lab, yrs in (("All years 1928-2025", None), ("1928-1949 only", (1928, 1949)), ("1950-2025 only", (1950, 2025)),
                     ("1980-2025 only", (1980, 2025))):
        st = vb.Set.boot(df, yrs)
        row = {"history": lab}
        for name, rule in (("Fixed 80%", sr.Rule("none", 0.8)), ("100% stocks", sr.Rule("none", 1.0)),
                           ("ECY rule", sr.Rule("ecys", 0.8, 1, 1.0, 0.5))):
            s = vb.score(rule, st)
            row[f"{name} rate"], row[f"{name} ce"] = s["rate"], s["ce"]
        plan.append(row)
        say(lab, {k: round(v, 2) for k, v in row.items() if k != "history"})
    pd.DataFrame(plan).to_csv(OUT / "plan_by_era.csv", index=False)
    (OUT / "log.txt").write_text("\n".join(log) + "\n")


if __name__ == "__main__":
    main()
