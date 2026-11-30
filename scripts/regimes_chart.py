"""Chart for the regime analysis (output/regimes/regimes.png)."""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "output" / "regimes"
INK, MUTED, GRID, ACCENT, GREY = "#0b0b0b", "#52514e", "#e5e4df", "#2a78d6", "#b9b8b2"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": MUTED,
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False})
vol = pd.read_csv(OUT / "rolling_vol.csv", parse_dates=["Date"]).set_index("Date")["vol10"].dropna()
sb = pd.read_csv(OUT / "stock_bond.csv").set_index("year")
plan = pd.read_csv(OUT / "plan_by_era.csv")
fig = plt.figure(figsize=(13, 8.4))
gs = fig.add_gridspec(2, 2, height_ratios=[1.1, 1], width_ratios=[1.35, 1])
a1 = fig.add_subplot(gs[0, :]); a2 = fig.add_subplot(gs[1, 0]); a3 = fig.add_subplot(gs[1, 1])
for a, b, lab in ((1913.9, 1934, "Fed founded 1913\nno SEC/FDIC yet"), (1934, 1950, "SEC, FDIC 1933–34;\nwar")):
    a1.axvspan(pd.Timestamp(f"{int(a)}-01-01"), pd.Timestamp(f"{int(b)}-01-01"), color=GREY, alpha=0.18, lw=0)
a1.plot(vol.index, vol, color=ACCENT, lw=1.8)
m71 = vol.loc[:"1913"].mean(); m50 = vol.loc["1960":].mean()
a1.text(pd.Timestamp("1882-01-01"), 27, "Before the Fed (1871–1913):\nabout as calm as after 1950", fontsize=9, color=MUTED)
a1.text(pd.Timestamp("1915-06-01"), 27, "1914–1949:\nthe wild stretch", fontsize=9, color=MUTED)
a1.set_ylabel("% a year"); a1.set_ylim(0, 32); a1.grid(axis="y", color=GRID, lw=0.6)
a1.set_title("Stock volatility over the previous 10 years (monthly real returns, S&P composite)", loc="left", fontsize=11, color=INK)
a2.plot(sb.index, sb["stock_bond_corr_20y"], color=INK, lw=1.8)
a2.axhline(0, color=GRID, lw=1)
a2.set_title("Stock–bond correlation over the previous 20 years (real, annual)", loc="left", fontsize=11, color=INK)
a2.set_ylim(-0.8, 0.8); a2.grid(axis="y", color=GRID, lw=0.6)
a2.text(2001, -0.62, "Bonds hedged stocks\n2000–2021", fontsize=8.5, color=MUTED)
x = np.arange(len(plan)); w = 0.26
for k, (col, lab, c) in enumerate((("100% stocks rate", "100% stocks", "#c0703a"), ("Fixed 80% rate", "Fixed 80% (plan)", GREY),
                                   ("ECY rule rate", "ECY rule", ACCENT))):
    a3.bar(x + (k - 1) * w, plan[col], w * 0.92, color=c, label=lab)
    for xi, v in zip(x, plan[col]):
        a3.text(xi + (k - 1) * w, v + 0.06, f"{v:.1f}", ha="center", fontsize=7.5, color=MUTED)
a3.set_xticks(x, [h.replace(" only", "").replace("All years ", "All\n") for h in plan.history], fontsize=8.5)
a3.set_ylim(3.5, 8.8); a3.set_ylabel("% of starting portfolio")
a3.set_title("Plan's safe starting rate, reshuffling\nonly that era's years", loc="left", fontsize=11, color=INK)
a3.legend(frameon=False, fontsize=8, loc="upper left"); a3.grid(axis="y", color=GRID, lw=0.6)
fig.tight_layout(); fig.savefig(OUT / "regimes.png", dpi=150)
