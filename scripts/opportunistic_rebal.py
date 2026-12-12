"""Daryanani (2008) "opportunistic rebalancing" against calendar rebalancing, inside the withdrawal plan, month by month.

Daryanani, "Opportunistic Rebalancing: A New Paradigm for Wealth Managers", Journal of Financial Planning, Jan 2008:
look often, trade only when an asset class drifts outside a band set relative to its target (best: +/-20% of the
target weight), and then trade only that class back to the edge of a tolerance band half as wide (+/-10%).

Assets, monthly, January 1927 - December 2025 (international stocks are left out: no monthly series back to 1927):
  value   0.25 x high + 0.75 x middle book-to-market portfolio (Ken French, value-weighted; tracks VTV)
  growth  low book-to-market portfolio (tracks VUG)
  (ECY portfolio: the new stock/bond target set each January is adopted in full under every rule; the rules
   differ only in how the mix is kept between Januaries)
  bonds   half T-bills (the year's bill return spread evenly over its months) and half a 10-year Treasury repriced
          each month from Shiller's monthly long-term yield (a par bond held one month)
Inflation: Shiller's monthly CPI.
Portfolios: 40/40/20 value/growth/bonds (80% stocks, half each style), and the ECY stock/bond rule (stock share set
each January, split 50/50 value/growth). Withdrawal plan as everywhere else (recommended settings), but simulated
month by month: spending set each January, the year's withdrawal taken at year end pro rata from every asset class,
asset weights drifting monthly and rebalanced by each rule. Reshuffled history: the same stationary block bootstrap of
whole calendar years (1928-2025), months kept in order inside each year. Starting rate set for 2% run-out.
Usage: python3 scripts/opportunistic_rebal.py <French BE-ME monthly csv> <datasets/s-and-p-500 data.csv>
Outputs output/rebalancing/*
"""
from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts"), str(ROOT)]
from bengen import alt, vec, stockrule as sr  # noqa: E402
import valuation_best as vb  # noqa: E402

OUT = ROOT / "output" / "rebalancing"
OUT.mkdir(parents=True, exist_ok=True)
P0, WTS = vb.P, vb.WTS
Y0, Y1 = 1928, 2025


def par_bond_return(y0, y1, n=10.0):
    """One-month return of a 10-year par bond bought at yield y0 and repriced at y1 with 10 - 1/12 years left."""
    c, m = y0 / 2, n - 1 / 12
    k = np.arange(1, int(np.ceil(m * 2)) + 1)
    t = m * 2 - (k[-1] - k)                                   # coupon times in half-years
    t = t[t > 0]
    disc = (1 + y1 / 2) ** (-t)
    price = c * disc.sum() + disc[-1]
    return price - 1                                          # dirty price: includes the month's accrued coupon


def monthly_data(french, shiller):
    m = pd.read_csv(french, sep=";", index_col=0)
    m.index = pd.PeriodIndex([f"{i // 100}-{i % 100:02d}" for i in m.index.astype(int)], freq="M")
    m = m.replace([-99.99, -999], np.nan) / 100
    s = pd.read_csv(shiller, parse_dates=["Date"]).set_index("Date")
    s.index = s.index.to_period("M")
    y = s["Long Interest Rate"] / 100
    b10 = pd.Series([par_bond_return(a, b) for a, b in zip(y.shift(1).values, y.values)], index=y.index)
    cpi = s["Consumer Price Index"]
    infl = cpi / cpi.shift(1) - 1
    sh = pd.read_csv(ROOT / "data/raw/shiller_annual.csv").set_index("year")["bills"]
    dam = pd.read_csv(ROOT / "data/raw/damodaran_returns.csv").set_index("year")["tbill_3m"] / 100
    bills_a = sh.combine_first(dam)
    idx = pd.period_range("1927-01", "2025-12", freq="M")
    bills = pd.Series([(1 + bills_a[p.year]) ** (1 / 12) - 1 for p in idx], index=idx)
    d = pd.DataFrame({"value": 0.25 * m["Hi 30"] + 0.75 * m["Med 40"], "growth": m["Lo 30"],
                      "bonds": 0.5 * bills + 0.5 * b10.reindex(idx), "infl": infl.reindex(idx)}, index=idx)
    assert not d.isna().any().any(), d[d.isna().any(axis=1)]
    return d


class MSet:
    """Reshuffled (or historical) retirements of whole calendar years, monthly returns inside."""
    def __init__(self, d, year_idx, years):
        R = d[["value", "growth", "bonds"]].values.reshape(len(years), 12, 3)
        I = d["infl"].values.reshape(len(years), 12)
        self.R = R[year_idx]                                   # (n, T, 12, 3)
        self.I = (1 + I[year_idx]).prod(axis=2) - 1            # annual inflation (n, T)
        xs = vb.frame("plan")["x_ecys"].reindex(years).fillna(0).values
        self.X = xs[year_idx]


def targets(rule, st):
    """(n, T, 3) target weights each January."""
    W = sr.shares(rule, st.X) if rule is not None else np.full(st.X.shape, 0.8)
    return np.stack([W / 2, W / 2, 1 - W], axis=-1)


def simulate(p, st, tgt, mode, band=0.20, tol=0.5, look=1):
    """mode: 'annual' | 'quarterly' | 'monthly' | 'none' | 'opportunistic' (relative band, look every `look` months)."""
    n, T = st.X.shape
    hold = tgt[:, 0, :].copy()                                 # dollars per asset (portfolio starts at 1)
    price = np.ones(n)
    spend = np.full(n, p.rate)
    reals = np.empty((n, T))
    depleted = np.zeros(n, dtype=bool)
    hi_g, lo_g = p.rate * (1 + p.band), p.rate * (1 - p.band)
    dr = p.drifts(T)
    plan_f = np.cumprod(1 + dr)
    trades = np.zeros(n)
    for t in range(T):
        total = hold.sum(axis=1)
        if t > 0:
            price = price * (1 + st.I[:, t - 1])
            spend = spend * (1 + st.I[:, t - 1]) * (1 + dr[t])
            alive = total > 0
            wr = np.where(alive, spend / np.where(alive, total, 1), np.inf)
            spend = np.where(alive & (wr > hi_g), spend * (1 - p.cut_step), spend)
            spend = np.where(alive & (wr < lo_g), spend * (1 + p.raise_step), spend)
            plan = p.rate * price * plan_f[t]
            if p.floor > 0:
                spend = np.maximum(spend, p.floor * (p.rate * price if p.floor_flat else plan))
            if p.ceiling > 0:
                spend = np.minimum(spend, p.ceiling * plan)
        tg = tgt[:, t, :]
        if t > 0 and mode not in ("none", "opportunistic"):
            hold = tg * hold.sum(axis=1, keepdims=True)        # calendar rules reset each January
        elif t > 0 and mode == "opportunistic":
            moved = np.abs(tg - tgt[:, t - 1, :]).max(axis=1) > 1e-9   # a new ECY target is an allocation change:
            hold = np.where(moved[:, None], tg * hold.sum(axis=1, keepdims=True), hold)   # adopt it in full
        for mth in range(12):
            hold = hold * (1 + st.R[:, t, mth, :])
            tot = hold.sum(axis=1, keepdims=True)
            if mode == "monthly" or (mode == "quarterly" and mth % 3 == 2 and mth != 11):
                hold = tg * tot
            elif mode == "opportunistic" and (t * 12 + mth) % look == look - 1:
                w = np.where(tot > 0, hold / np.where(tot > 0, tot, 1), tg)
                zero = tg <= 1e-12
                dev = np.where(zero, 0.0, (w - tg) / np.where(zero, 1, tg))
                out = (np.abs(dev) > band) | (zero & (w > 1e-9))
                if out.any():
                    neww = np.where(out, np.where(zero, 0.0, tg * (1 + np.sign(dev) * band * tol)), w)
                    # offset the trades across the in-band classes, in proportion to their weights
                    resid = 1 - neww.sum(axis=1, keepdims=True)
                    inb = np.where(out, 0.0, neww)
                    share = np.where(inb.sum(axis=1, keepdims=True) > 0, inb / np.maximum(inb.sum(axis=1, keepdims=True), 1e-12), 0)
                    neww = neww + resid * share
                    any_out = out.any(axis=1)
                    hold = np.where(any_out[:, None], neww * tot, hold)
                    trades += any_out
        total = hold.sum(axis=1)
        take = np.minimum(spend, total)
        depleted |= take < spend - 1e-12
        frac = np.where(total > 0, (total - take) / np.where(total > 0, total, 1), 0)
        hold = hold * frac[:, None]                            # withdraw pro rata
        reals[:, t] = take / price
    final = hold.sum(axis=1) / (price * (1 + st.I[:, T - 1]))
    return {"reals": reals, "depleted": depleted, "final": final, "trades_per_year": trades.mean() / T}


def rate_at(st, tgt, mode, **kw):
    lo, hi, ok = 0.03, 0.10, 0.03
    for _ in range(10):
        mid = (lo + hi) / 2
        if simulate(replace(P0, rate=mid), st, tgt, mode, **kw)["depleted"].mean() <= 0.02:
            ok, lo = mid, mid
        else:
            hi = mid
    return ok


def evaluate(st, tgt, mode, **kw):
    r = rate_at(st, tgt, mode, **kw)
    pr = replace(P0, rate=r)
    o = sr_out = simulate(pr, st, tgt, mode, **kw)
    m = vec.metrics(pr, sr_out, weights=WTS)
    o65 = simulate(replace(P0, rate=0.065), st, tgt, mode, **kw)
    return {"rate": r * 100, "ce": m["ce"], "ran_out_at_6.5": o65["depleted"].mean() * 100, "typ_1_10": m["typical_1_10"],
            "median_final": m["median_final"], "trades_per_year": o["trades_per_year"]}


MODES = [("No rebalancing", "none", {}), ("Calendar: annual (the model so far)", "annual", {}),
         ("Calendar: quarterly", "quarterly", {}), ("Calendar: monthly", "monthly", {}),
         ("Opportunistic: 20% bands, monthly looks", "opportunistic", {"band": 0.20, "look": 1}),
         ("Opportunistic: 20% bands, quarterly looks", "opportunistic", {"band": 0.20, "look": 3}),
         ("Opportunistic: 10% bands, monthly looks", "opportunistic", {"band": 0.10, "look": 1}),
         ("Opportunistic: 25% bands, monthly looks", "opportunistic", {"band": 0.25, "look": 1})]


def hist_stats(d, mode, band=0.2, look=1):
    """Buy, drift and rebalance 40/40/20 over the whole 1927-2025 record with no withdrawals."""
    tg = np.array([0.4, 0.4, 0.2])
    h = tg.copy()
    vals, trades = [], 0
    R = d[["value", "growth", "bonds"]].values
    for i, r in enumerate(R):
        h = h * (1 + r)
        tot = h.sum()
        mth = i % 12
        if mode == "monthly" or (mode == "quarterly" and mth % 3 == 2) or (mode == "annual" and mth == 11):
            h = tg * tot
            trades += 1
        elif mode == "opportunistic" and i % look == look - 1:
            w = h / tot
            dev = (w - tg) / tg
            out = np.abs(dev) > band
            if out.any():
                nw = np.where(out, tg * (1 + np.sign(dev) * band * 0.5), w)
                inb = np.where(out, 0, nw)
                nw = nw + (1 - nw.sum()) * inb / inb.sum()
                h = nw * tot
                trades += 1
        vals.append(h.sum())
    v = pd.Series(vals, index=d.index)
    real = v / (1 + d["infl"]).cumprod()
    mr = real.pct_change().fillna(real.iloc[0] - 1)
    yrs = len(v) / 12
    return {"real_cagr": (real.iloc[-1] ** (1 / yrs) - 1) * 100, "vol": mr.std() * np.sqrt(12) * 100,
            "max_drawdown": (real / real.cummax() - 1).min() * 100, "rebalances_per_year": trades / yrs}


def main():
    d = monthly_data(sys.argv[1], sys.argv[2])
    d.to_csv(OUT / "monthly_assets.csv")
    log = []
    say = lambda *a: (print(*a, flush=True), log.append(" ".join(map(str, a))))
    hs = pd.DataFrame([{"rule": name, **hist_stats(d, mode, **{k: v for k, v in kw.items()})} for name, mode, kw in MODES])
    hs.to_csv(OUT / "history_40_40_20.csv", index=False)
    say("40/40/20 value/growth/bonds, 1927-2025, no withdrawals:\n" + hs.round(2).to_string(index=False))

    years = np.arange(1927, 2026)
    use = years[years >= Y0]
    dd = d[d.index.year >= Y0]
    idx = alt.bootstrap_index(len(use), vb.N, 30, vb.BLOCK, vb.SEED)
    full = MSet(dd, idx, use)
    rows = []
    for pname, rule in (("80% stocks (40 value / 40 growth / 20 bonds)", None),
                        ("ECY stock/bond rule, stocks half value, half growth", sr.Rule("ecys", 0.8, 1, 1.0, 0.5))):
        tgt = targets(rule, full)
        for name, mode, kw in MODES:
            e = evaluate(full, tgt, mode, **kw)
            rows.append({"portfolio": pname, "rule": name, **e})
            say(pname, "|", name, {k: round(v, 2) for k, v in e.items()})
    res = pd.DataFrame(rows)
    res.to_csv(OUT / "plan_results.csv", index=False)
    # halves: is the opportunistic edge (if any) consistent?
    half = []
    for lab, (a, b) in (("1928-1976", (1928, 1976)), ("1977-2025", (1977, 2025))):
        yy = np.arange(a, b + 1)
        ds = d[(d.index.year >= a) & (d.index.year <= b)]
        st = MSet(ds, alt.bootstrap_index(len(yy), vb.N, 30, vb.BLOCK, vb.SEED), yy)
        tgt = targets(None, st)
        for name, mode, kw in MODES[:2] + MODES[4:5]:
            e = evaluate(st, tgt, mode, **kw)
            half.append({"history": lab, "rule": name, **e})
            say(lab, "|", name, {k: round(v, 2) for k, v in e.items() if k in ("rate", "ce", "trades_per_year")})
    pd.DataFrame(half).to_csv(OUT / "halves.csv", index=False)
    (OUT / "log.txt").write_text("\n".join(log) + "\n")


if __name__ == "__main__":
    main()
