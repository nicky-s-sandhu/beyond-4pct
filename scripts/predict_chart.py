"""Chart: out-of-sample R^2 of return forecasts, next year vs next 10 years (output/predict/oos_r2.png)."""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "output" / "predict"
INK, MUTED, GRID, ACCENT, GREY, BAD = "#0b0b0b", "#52514e", "#e5e4df", "#2a78d6", "#b9b8b2", "#c0703a"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": MUTED,
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False})
NAMES = {"ecy alone": "ECY", "log_cape alone": "CAPE", "infl_1y alone": "Last year's inflation",
         "real_bill alone": "Real T-bill rate", "infl_10y alone": "10-year inflation", "log_dy alone": "Dividend yield",
         "gs10 alone": "10-year Treasury yield", "ret_1y alone": "Last year's return (momentum)", "AR(1)": "AR(1) on returns",
         "Average of one-signal forecasts": "Average of one-signal models", "Ridge (all signals)": "Ridge, all signals",
         "Lasso (all signals)": "Lasso, all signals", "Boosted trees (all signals)": "Boosted trees, all signals",
         "All signals (OLS)": "Regression on all 12 signals"}
a = pd.read_csv(OUT / "oos_1y_1946_2025.csv").set_index("model")
b = pd.read_csv(OUT / "oos_10y_1946_2016.csv").set_index("model")
order = [k for k in NAMES if k in a.index]
fig, axes = plt.subplots(1, 2, figsize=(13, 6.4), sharey=True)
for ax, d, title in ((axes[0], a, "Next year's return (forecasts 1946–2025)"),
                     (axes[1], b, "Next 10 years' return (start years 1946–2016)")):
    v = np.array([d.loc[k, "oos_r2_pct"] if k in d.index else np.nan for k in order])
    y = np.arange(len(order))[::-1]
    shown = np.clip(v, -20, None)
    cols = [ACCENT if k == "ecy alone" else (GREY if x >= 0 else BAD) for k, x in zip(order, v)]
    ax.barh(y, shown, color=cols, height=0.62)
    for yi, x, s in zip(y, v, shown):
        if np.isnan(x):
            ax.text(0.5, yi, "n/a", va="center", fontsize=8, color=MUTED)
            continue
        if x < -20:
            ax.text(-19.4, yi, f"{x:.0f}% (cut off)", va="center", ha="left", fontsize=8.5, color="white", fontweight="bold")
        else:
            ax.text(s + (0.6 if x >= 0 else -0.6), yi, f"{x:.1f}%", va="center", ha="left" if x >= 0 else "right",
                    fontsize=8.5, color=INK)
    ax.axvline(0, color=MUTED, lw=1)
    ax.set_yticks(y, [NAMES[k] for k in order]); ax.set_xlim(-24, 36 if d is b else 8)
    ax.set_title(title, loc="left", fontsize=11, color=INK); ax.grid(axis="x", color=GRID, lw=0.6)
    ax.set_xlabel("Out-of-sample R² vs the historical average, %")
fig.suptitle("Only ECY beats a plain average at both horizons; the next year is barely predictable (best 2.7%), the next decade more so (31%)",
             x=0.01, ha="left", fontsize=12)
fig.text(0.01, 0.005, "Below 0 = worse than simply forecasting the historical average. Each forecast uses only data before that year.", fontsize=8.5, color=MUTED)
fig.tight_layout(rect=(0, 0.03, 1, 1)); fig.savefig(OUT / "oos_r2.png", dpi=150)
