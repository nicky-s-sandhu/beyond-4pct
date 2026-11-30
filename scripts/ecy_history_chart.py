"""Shiller's excess CAPE yield each January, 1881-2026, with its median to date (output/regimes/ecy_history.png)."""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
INK, MUTED, GRID, ACCENT, GREY = "#0b0b0b", "#52514e", "#e5e4df", "#2a78d6", "#b9b8b2"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": MUTED,
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False})
e = pd.read_csv(ROOT / "data/raw/shiller_ecy_jan.csv").set_index("year")["ecy"] * 100
med = e.expanding(min_periods=10).median()
fig, ax = plt.subplots(figsize=(13, 5.6))
ax.axvspan(1914, 1950, color=GREY, alpha=0.18, lw=0)
ax.text(1923, 23, "1914–1949", fontsize=9, color=MUTED)
ax.fill_between(e.index, e, med, where=e < med, color=ACCENT, alpha=0.12, lw=0, interpolate=True)
ax.plot(e.index, e, color=INK, lw=1.7, label="Excess CAPE yield (January)")
ax.plot(med.index, med, color=ACCENT, lw=1.3, ls="--", label="Its median to date")
ax.axhline(0, color=GRID, lw=1)
notes = {1921: "1921", 1929: "1929", 1950: "1950", 1966: "1966", 1982: "1982", 2000: "2000", 2009: "2009", 2026: "2026"}
for y, lab in notes.items():
    v = e.loc[y]
    ax.scatter([y], [v], color=INK, s=14, zorder=3)
    off = {1921: (24, -4), 1929: (-30, -6), 1950: (0, 9), 1966: (0, -15), 1982: (-26, 6), 2000: (0, -15),
           2009: (0, 9), 2026: (-10, -16)}[y]
    ax.annotate(f"{lab}: {v:.1f}%", (y, v), xytext=off, textcoords="offset points", ha="center", fontsize=8.5,
                color=INK, bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.85))
ax.set_ylim(-3, 24.5); ax.set_xlim(1879, 2029); ax.set_ylabel("% a year")
ax.grid(axis="y", color=GRID, lw=0.6)
ax.legend(frameon=False, fontsize=9, loc="upper right")
ax.set_title("Stocks' extra yield over real Treasury yields, 1881–2026: today 1.5%, against a 3.2% median",
             loc="left", fontsize=12, color=INK)
fig.text(0.01, 0.01, "ECY = 1/CAPE − (10-year Treasury yield − annualised CPI inflation over the past 10 years). Shaded blue: below its "
         "median to date (stocks dear vs bonds).\nSource: Shiller ie_data.xls to 2023; same formula with updated inputs for 2024–2026.",
         fontsize=8, color=MUTED)
fig.tight_layout(rect=(0, 0.05, 1, 1)); fig.savefig(ROOT / "output/regimes/ecy_history.png", dpi=150)
print(e.loc[[1921, 1929, 1950, 1966, 1982, 2000, 2009, 2026]].round(2).to_dict(), round(med.iloc[-1], 2))
