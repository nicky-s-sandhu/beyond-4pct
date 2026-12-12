"""Chart for the opportunistic rebalancing test (output/rebalancing/rebalancing.png)."""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "output" / "rebalancing"
INK, MUTED, GRID, ACCENT, GREY, WARM = "#0b0b0b", "#52514e", "#e5e4df", "#2a78d6", "#b9b8b2", "#c0703a"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": MUTED,
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False})
r = pd.read_csv(OUT / "plan_results.csv")
CAL = {"No rebalancing": 0, "Calendar: annual (the model so far)": 1, "Calendar: quarterly": 4, "Calendar: monthly": 12}
fig, axes = plt.subplots(1, 2, figsize=(14, 5.8), sharey=True)
for ax, (pname, sub) in zip(axes, r.groupby("portfolio", sort=False)):
    sub = sub.reset_index(drop=True)
    y = np.arange(len(sub))[::-1]
    base = sub.loc[sub.rule.str.startswith("Calendar: annual"), "rate"].iloc[0]
    cols = [ACCENT if s.startswith("Opportunistic") else (GREY if s.startswith("Calendar") else WARM) for s in sub.rule]
    ax.barh(y, sub.rate, color=cols, height=0.62)
    for yi, (_, row) in zip(y, sub.iterrows()):
        tr = CAL.get(row.rule, row.trades_per_year)
        extra = " + January ECY reset" if (row.rule.startswith("Opportunistic") and pname.startswith("ECY")) else ""
        ax.text(row.rate + 0.03, yi, f"{row.rate:.2f}%   ({tr:.1f} trades a year{extra})", va="center", fontsize=8.5, color=INK)
    ax.axvline(base, color=MUTED, lw=0.8, ls="--")
    ax.set_xlim(5.6, 8.2); ax.set_yticks(y, sub.rule.str.replace(" (the model so far)", " (current model)"), fontsize=9.5)
    ax.set_title(pname, loc="left", fontsize=11, color=INK); ax.grid(axis="x", color=GRID, lw=0.6)
    ax.set_xlabel("Safe starting rate: 2% of reshuffled 1928–2025 retirements run out")
fig.suptitle("Opportunistic rebalancing (Daryanani 2008) matches annual rebalancing on outcomes, with fewer trades",
             x=0.01, ha="left", fontsize=12.5)
fig.text(0.01, 0.01, "US value, growth and bonds, monthly 1927–2025; withdrawals once a year. Dashed line: annual rebalancing.",
         fontsize=8.5, color=MUTED)
fig.tight_layout(rect=(0, 0.03, 1, 1)); fig.savefig(OUT / "rebalancing.png", dpi=150)
