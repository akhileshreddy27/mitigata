"""Static charts for the board deck and the GTM document (SVG, light surface).

Colour jobs: blue = the number we stand behind / actuals; orange = reductions
(what the raw CRM overstates); gray = totals and reference lines.  Every chart
is direct-labelled so identity never relies on colour alone.
"""
from __future__ import annotations

import io

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

BLUE, ORANGE, AQUA, GRAY, INK, INK2, GRID, SURF = "#2a78d6", "#eb6834", "#1baf7a", "#8a8984", "#0b0b0b", "#52514e", "#e6e5e1", "#ffffff"
LIGHT_BLUE = "#cfe0f5"
plt.rcParams.update({"font.family": "Arial", "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
                     "svg.fonttype": "none"})


def _svg(fig) -> str:
    buf = io.StringIO()
    fig.savefig(buf, format="svg", bbox_inches="tight", facecolor=SURF)
    plt.close(fig)
    s = buf.getvalue()
    return s[s.find("<svg"):]


def waterfall(steps: pd.DataFrame, title: str = "", w: float = 7.6, h: float = 3.6, fmt="{:,.1f}", ymin: float = 0.0, ref=None) -> str:
    """steps: columns label, value, kind ('total' | 'delta').  ymin > 0 zooms the axis (stated on the chart)."""
    fig, ax = plt.subplots(figsize=(w, h))
    run = 0.0
    xs = np.arange(len(steps))
    for i, r in enumerate(steps.itertuples()):
        if r.kind == "total":
            ax.bar(i, r.value - ymin, bottom=ymin, color=GRAY if i not in (len(steps) - 1,) else BLUE, width=0.62, edgecolor=SURF, linewidth=2)
            run = r.value
            ax.text(i, r.value, fmt.format(r.value), ha="center", va="bottom", fontsize=9.5, color=INK, fontweight="bold")
        else:
            bottom = run if r.value >= 0 else run + r.value
            ax.bar(i, abs(r.value), bottom=bottom, color=BLUE if r.value >= 0 else ORANGE, width=0.62, edgecolor=SURF, linewidth=2)
            ax.text(i, bottom + abs(r.value), ("+" if r.value >= 0 else "") + fmt.format(r.value), ha="center", va="bottom", fontsize=9, color=INK2)
            run += r.value
    ax.set_xticks(xs)
    ax.set_xticklabels([str(l).replace(" ", chr(10), 1) for l in steps["label"]], fontsize=8.6, color=INK2)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.set_ylabel("INR Cr")
    top = max(steps["value"].where(steps["kind"] == "total").max(), ref or 0)
    ax.set_ylim(ymin, ymin + (top - ymin) * 1.12)
    if ref:
        ax.axhline(ref, color=INK2, linewidth=1.2, linestyle=(0, (4, 3)))
        ax.text(len(steps) - 0.5, ref, f"Board target {ref:.0f}", ha="right", va="bottom", fontsize=9, color=INK2)
    if ymin > 0:
        ax.set_title(f"y-axis starts at {ymin:.0f}", loc="right", fontsize=8, color=INK2)
    if title:
        ax.set_title(title, loc="left", fontsize=11, color=INK)
    return _svg(fig)


def cumulative(actual: pd.Series, fc: dict[str, pd.Series], plan: pd.Series, w=7.4, h=3.4) -> str:
    """actual: month -> booked; fc: scenario -> month -> forecast; plan: month -> target (all INR Cr)."""
    fig, ax = plt.subplots(figsize=(w, h))
    months = list(actual.index) + list(fc["base"].index)
    x = np.arange(len(months))
    ca = actual.cumsum()
    na = len(actual)
    ax.plot(x, plan.reindex(months).cumsum().values, color=GRAY, linewidth=2, linestyle=(0, (4, 3)))
    ax.text(x[-1] + 0.15, plan.sum(), f"Board target {plan.sum():.0f}", va="center", fontsize=9, color=INK2)
    ax.plot(x[:na], ca.values, color=BLUE, linewidth=2.2, marker="o", markersize=4)
    end = ca.iloc[-1]
    for key in ("low", "high"):
        fc[key] = pd.concat([pd.Series({actual.index[-1]: 0.0}), fc[key]]).cumsum() + end
    base = pd.concat([pd.Series({actual.index[-1]: 0.0}), fc["base"]]).cumsum() + end
    xb = x[na - 1:]
    ax.fill_between(xb, fc["low"].values, fc["high"].values, color=LIGHT_BLUE, linewidth=0)
    ax.plot(xb, base.values, color=BLUE, linewidth=2.2, linestyle=(0, (5, 2)))
    ax.text(x[-1] + 0.15, base.iloc[-1], f"Forecast {base.iloc[-1]:.0f}", va="center", fontsize=9, color=BLUE, fontweight="bold")
    ax.text(x[-1] + 0.15, fc["low"].iloc[-1] - 6, f"range {fc['low'].iloc[-1]:.0f}-{fc['high'].iloc[-1]:.0f}", va="center", fontsize=8.5, color=INK2)
    ax.text(x[na - 1], end + 12, f"Booked {end:.0f}", ha="right", fontsize=9, color=INK)
    ax.set_xticks(x)
    ax.set_xticklabels([m.strftime("%b") for m in months], fontsize=9)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.set_ylabel("Cumulative bookings, INR Cr")
    ax.set_xlim(-0.3, len(months) + 1.6)
    return _svg(fig)


def pod_dots(df: pd.DataFrame, w=7.4, h=2.9) -> str:
    """df index pod; columns target, base, low, high (INR Cr)."""
    fig, ax = plt.subplots(figsize=(w, h))
    df = df.sort_values("target")
    y = np.arange(len(df))
    for i, (pod, r) in enumerate(df.iterrows()):
        ax.plot([r["low"], r["high"]], [i, i], color=LIGHT_BLUE, linewidth=7, solid_capstyle="round")
        ax.plot(r["target"], i, marker="|", markersize=16, markeredgewidth=2.5, color=INK2)
        ax.plot(r["base"], i, marker="o", markersize=8, color=BLUE, markeredgecolor=SURF, markeredgewidth=1.5)
        gap = r["base"] - r["target"]
        ax.text(max(r["target"], r["high"]) + 4, i, f"{gap:+.0f}", va="center", fontsize=9.5,
                color=INK if gap >= 0 else INK, fontweight="bold")
    ax.set_yticks(y)
    ax.set_yticklabels([p.replace(" Pod", "") for p in df.index])
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.set_xlabel("FY27 bookings, INR Cr   (dot = forecast, band = low-high, tick = target, number = gap)")
    ax.set_xlim(0, df[["target", "high"]].max().max() * 1.15)
    return _svg(fig)


def hbars(labels, values, fmt="{:.0%}", color=BLUE, w=3.6, h=2.4, xlabel="", highlight=None) -> str:
    fig, ax = plt.subplots(figsize=(w, h))
    y = np.arange(len(labels))[::-1]
    cols = [ORANGE if highlight and highlight(l, v) else color for l, v in zip(labels, values)]
    ax.barh(y, values, color=cols, height=0.62, edgecolor=SURF, linewidth=2)
    for yi, v in zip(y, values):
        ax.text(v, yi, " " + fmt.format(v), va="center", fontsize=9, color=INK)
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=9)
    ax.xaxis.set_visible(False)
    ax.spines["bottom"].set_visible(False)
    ax.set_xlim(0, max(values) * 1.3)
    if xlabel:
        ax.set_title(xlabel, loc="left", fontsize=9.5, color=INK2)
    return _svg(fig)
