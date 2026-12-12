"""Chart for the value/growth switch test (output/vg_switch/vg_switch.png)."""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "output" / "vg_switch"
INK, MUTED, GRID, ACCENT, GREY, WARM = "#0b0b0b", "#52514e", "#e5e4df", "#2a78d6", "#b9b8b2", "#c0703a"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": MUTED,
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False})
bk = pd.read_csv(OUT / "spread_by_ecy.csv").head(3)
c = pd.read_csv(OUT / "comparison.csv")
short = {"Market (cap-weighted S&P 500)": "Market (S&P 500)", "All growth": "All growth", "All value (index-like)": "All value",
         "50/50 value and growth": "50/50 value and growth"}
rows = [(short[k], c.loc[c.portfolio == k, "rate"].iloc[0], GREY) for k in short]
pick = lambda s: c[c.portfolio.str.startswith(s)].iloc[0]
rows += [("Switch: value when stocks dear", pick("Best 'more value when stocks are dear'").rate, WARM),
         ("Switch: value when stocks cheap", pick("Best 'more value when stocks are cheap'").rate, ACCENT),
         ("Switch: value at both extremes*", pick("Best switch").rate, ACCENT)]
rows2 = [("Fixed 80% stocks, market (plan)", pick("Fixed 80% stocks").rate, GREY),
         ("ECY stock/bond rule, market", pick("ECY stock/bond rule, market").rate, GREY),
         ("ECY stock/bond rule, 50/50 value-growth", pick("ECY stock/bond rule, all 50/50").rate, ACCENT),
         ("ECY stock/bond rule, all value", pick("ECY stock/bond rule, all value").rate, ACCENT),
         ("ECY stock/bond rule + value/growth switch*", pick("ECY stock/bond rule + best").rate, ACCENT)]
fig = plt.figure(figsize=(14, 6.6))
gs = fig.add_gridspec(1, 2, width_ratios=[0.75, 1.6])
a1 = fig.add_subplot(gs[0]); a2 = fig.add_subplot(gs[1])
x = np.arange(3)
vals = bk["value_minus_growth"].values
a1.bar(x, vals, color=[WARM if v < 0 else ACCENT for v in vals], width=0.6)
for xi, v, n in zip(x, vals, bk["years"]):
    a1.text(xi, v + (0.3 if v >= 0 else -0.9), f"{v:+.1f}", ha="center", fontsize=9.5, color=INK)
    a1.text(xi, -6.3, f"{n} years", ha="center", fontsize=8.5, color=MUTED)
a1.axhline(0, color=MUTED, lw=1)
a1.set_xticks(x, ["Stocks dear\n(ECY well below\nmedian)", "ECY near\nmedian", "Stocks cheap\n(ECY well above\nmedian)"], fontsize=9)
a1.set_ylim(-7, 8); a1.set_ylabel("Value minus growth, points a year")
a1.set_title("Value beat growth mainly when\nstocks were cheap (1928–2025)", loc="left", fontsize=11, color=INK)
a1.grid(axis="y", color=GRID, lw=0.6)
allrows = rows + [("", np.nan, "white")] + rows2
y = np.arange(len(allrows))[::-1]
for yi, (lab, v, col) in zip(y, allrows):
    if np.isnan(v):
        continue
    a2.barh(yi, v, color=col, height=0.62)
    a2.text(v + 0.06, yi, f"{v:.2f}%", va="center", fontsize=9, color=INK)
a2.set_yticks(y, [r[0] for r in allrows], fontsize=9.5); a2.set_xlim(5, 8.5); a2.set_ylim(-0.6, y[0] + 1.1)
a2.axvline(c.loc[c.portfolio.str.startswith("Fixed 80%"), "rate"].iloc[0], color=MUTED, lw=0.8, ls="--")
a2.text(5.05, y[0] + 0.62, "100% stocks (30% international)", fontsize=9, color=MUTED, style="italic")
a2.text(5.05, y[len(rows)] - 0.1, "With bonds: stock share fixed or set by ECY", fontsize=9, color=MUTED, style="italic")
a2.set_title("Safe starting rate in the plan (2% run out, reshuffled 1928–2025)", loc="left", fontsize=11, color=INK)
a2.grid(axis="x", color=GRID, lw=0.6)
fig.text(0.01, 0.01, "* Picked with all the data; tested on half the history it never saw, it lost to simply holding value in one direction and won in the other.",
         fontsize=8.5, color=MUTED)
fig.suptitle("Tilting to value when stocks are dear did not help; value paid off after crashes, and a steady 50/50 or value mix is nearly as good",
             x=0.01, ha="left", fontsize=12)
fig.tight_layout(rect=(0, 0.03, 1, 1)); fig.savefig(OUT / "vg_switch.png", dpi=150)
