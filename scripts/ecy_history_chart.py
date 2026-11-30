"""Shiller's excess CAPE yield each January, 1881-2026, with its median to date, overlaid with the S&P 500's real total
return: each calendar year (bars, right axis) and annualised over the next 10 years from that January (line).
Returns from Shiller's monthly data (github.com/datasets/s-and-p-500, path in argv[1]), January to January.
Outputs output/regimes/ecy_history.png and ecy_vs_returns.png"""
import sys
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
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

sys.path.insert(0, str(ROOT / "scripts"))
from regimes import monthly  # noqa: E402
m = monthly(sys.argv[1])["r"]
jan = (1 + m).cumprod()
jan = jan[jan.index.month == 1]
jan.index = jan.index.year
ann = (jan.shift(-1) / jan - 1) * 100                                   # Jan y -> Jan y+1
fwd10 = ((jan.shift(-10) / jan) ** 0.1 - 1) * 100                       # Jan y -> Jan y+10, annualised
cpi = pd.read_csv(sys.argv[1], parse_dates=["Date"]).set_index("Date")["Consumer Price Index"]
cpi = cpi[cpi.index.month == 1]
cpi.index = cpi.index.year
infl = (cpi.shift(-1) / cpi - 1) * 100                                 # CPI, Jan y -> Jan y+1
sh = pd.read_csv(ROOT / "data/raw/shiller_annual.csv").set_index("year")["bills"] * 100
dam = pd.read_csv(ROOT / "data/raw/damodaran_returns.csv").set_index("year")["tbill_3m"]
bills = sh.combine_first(dam.loc[2023:])                               # T-bill return in year y
fig, (ax, ax3) = plt.subplots(2, 1, figsize=(13, 9.2), sharex=True, gridspec_kw={"height_ratios": [1.6, 1]})
ax2 = ax.twinx()
ax2.bar(ann.index, ann, width=0.8, color=[ACCENT if v >= 0 else "#c0703a" for v in ann.fillna(0)], alpha=0.22, lw=0)
ax2.set_ylim(-60, 60); ax2.set_ylabel("S&P 500 real return that year (bars), %", color=MUTED)
ax2.spines["right"].set_visible(True); ax2.spines["top"].set_visible(False)
ax.set_zorder(ax2.get_zorder() + 1); ax.patch.set_visible(False)
ax.plot(e.index, e, color=INK, lw=1.8, label="Excess CAPE yield, January")
ax.plot(med.index, med, color=INK, lw=1, ls=":", label="ECY median to date")
ax.plot(fwd10.index, fwd10, color=ACCENT, lw=2.2, label="S&P 500 real return over the next 10 years, a year")
ax.axhline(0, color=GRID, lw=1)
ax.set_ylim(-6, 24); ax.set_xlim(1879, 2029); ax.set_ylabel("% a year (lines)")
ax.grid(axis="y", color=GRID, lw=0.6)
ok = e.index.intersection(fwd10.dropna().index)
c_all = np.corrcoef(e.loc[ok], fwd10.loc[ok])[0, 1]
post = ok[ok >= 1946]
c_post = np.corrcoef(e.loc[post], fwd10.loc[post])[0, 1]
c_ann = np.corrcoef(e.loc[e.index.intersection(ann.dropna().index)], ann.loc[e.index.intersection(ann.dropna().index)])[0, 1]
ax.legend(frameon=False, fontsize=9, loc="upper right")
ax.set_title(f"ECY tracks the next decade's stock returns (correlation {c_all:.2f}; {c_post:.2f} since 1946), not the next year's ({c_ann:.2f})",
             loc="left", fontsize=12, color=INK)
ax3.plot(bills.index, bills, color="#2f8f5b", lw=1.8, label="3-month T-bill return (nominal)")
ax3.plot(infl.dropna().index, infl.dropna(), color="#c0703a", lw=1.6, label="CPI inflation")
ax3.fill_between(bills.index, bills, infl.reindex(bills.index), where=bills < infl.reindex(bills.index),
                 color="#c0703a", alpha=0.12, lw=0, interpolate=True, label="Bills lost to inflation")
ax3.axhline(0, color=GRID, lw=1)
ax3.set_ylim(-16, 22); ax3.set_ylabel("% that year"); ax3.grid(axis="y", color=GRID, lw=0.6)
ax3.legend(frameon=False, fontsize=9, loc="lower right", ncol=3)
ax3.set_title("Cash and inflation: T-bills beat inflation in most decades, but not during the World Wars, the 1970s or the 2010s",
              loc="left", fontsize=11, color=INK)
fig.text(0.01, 0.01, "Lines: ECY (black) and the S&P 500's annualised real total return over the 10 years starting that January (blue; last start 2016). "
         "Bars: real total return Jan to Jan.\nBottom: short-term rates from the Jorda-Schularick-Taylor database to 2020 (early US short rates there are sparse, hence nearly flat before 1930), "
         "Damodaran 3-month T-bills after; CPI January to January.\nSources: Shiller ie_data.xls and monthly S&P composite data (datasets/s-and-p-500); ECY for 2024-2026 from Shiller's formula.", fontsize=8, color=MUTED)
fig.tight_layout(rect=(0, 0.055, 1, 1)); fig.savefig(ROOT / "output/regimes/ecy_vs_returns.png", dpi=150)
print("corr fwd10 all", round(c_all, 2), "post-1946", round(c_post, 2), "next-year", round(c_ann, 2), "last fwd10", fwd10.dropna().index[-1])
print(e.loc[[1921, 1929, 1950, 1966, 1982, 2000, 2009, 2026]].round(2).to_dict(), round(med.iloc[-1], 2))
