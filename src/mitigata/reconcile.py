"""Forecast explainer, sensitivities, forecast -> plan -> stretch reconciliation,
and the capacity-view vs pipeline-view reconciliation (Part A).

Everything here is derived from outputs that forecast.py already produced or
from re-running its blocks with one input changed at a time.  The sensitivity
table is a one-at-a-time stress test, not a probability distribution.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as C
from . import forecast as F

MCOLS = [m.strftime("%b-%y") for m in F.MONTHS]


def _calib(fc: dict) -> tuple[float, float]:
    rb = fc["backtest_block_b"]["realised_over_model"].mean()
    rc = fc["backtest_block_c"]["realised_over_model"].mean()
    return float(rb), float(rc)


def _block_b(scored: pd.DataFrame, rb: float, pre_po_mult: float = 1.0, include_stale: bool = True) -> float:
    s = scored if include_stale else scored[~scored["is_stale"]]
    late = s["stage"].isin(C.LATE_STAGES)
    return float(s.loc[late, MCOLS].sum().sum() + s.loc[~late, MCOLS].sum().sum() * rb * pre_po_mult)


def _block_c(newp: pd.DataFrame, rc: float, mult: float = 1.0) -> float:
    return float(newp[newp["scenario"] == "base"][MCOLS].sum().sum() * rc * mult)


# ============================================================================ explainer
def block_b_by_stage(fc: dict) -> pd.DataFrame:
    rb, _ = _calib(fc)
    s = fc["scored_open_deals"].copy()
    late = s["stage"].isin(C.LATE_STAGES)
    s["model_nov_mar"] = s[MCOLS].sum(axis=1)
    s["calibrated_nov_mar"] = np.where(late, s["model_nov_mar"], s["model_nov_mar"] * rb)
    order = {st: i for i, st in enumerate(C.OPEN_STAGES)}
    t = s.groupby("stage").agg(deals=("deal_id", "size"), open_value_inr=("amount_inr", "sum"), avg_win_prob=("p_win", "mean"),
                               avg_share_closing_by_mar=("p_close_by_mar", "mean"), model_inr=("model_nov_mar", "sum"),
                               forecast_inr=("calibrated_nov_mar", "sum"))
    t = t.sort_index(key=lambda i: i.map(order))
    t.loc["Total"] = [t["deals"].sum(), t["open_value_inr"].sum(), np.nan, np.nan, t["model_inr"].sum(), t["forecast_inr"].sum()]
    return t


def block_c_explainer(d: pd.DataFrame, fc: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Monthly pipeline creation history and what each reference window yielded."""
    D = d[~d["is_excluded"]]
    cr = D.assign(m=D["create_date"].dt.to_period("M").dt.to_timestamp())
    created = cr[cr["m"] >= "2025-10-01"].groupby("m").agg(deals_created=("deal_id", "size"), value_created_inr=("amount_inr", "sum"))
    y = fc["new_pipeline_yield"]
    _, rc = _calib(fc)
    win = y.groupby("ref_date").agg(yield_5m_inr=("yield_inr", "sum"), yield_5m_scaled_inr=("yield_scaled_inr", "sum"))
    win["creation_growth_factor"] = win["yield_5m_scaled_inr"] / win["yield_5m_inr"]
    win["after_calibration_inr"] = win["yield_5m_scaled_inr"] * rc
    return created.reset_index().rename(columns={"m": "month"}), win.reset_index()


# ============================================================================ sensitivities
def sensitivity(d: pd.DataFrame, sh: pd.DataFrame, fin: pd.DataFrame, fc: dict) -> pd.DataFrame:
    rb, rc = _calib(fc)
    booked = fin[(fin["month"] >= C.FY_START) & (fin["month"] <= C.SNAPSHOT_DATE)]["bookings_inr"].sum()
    scored, newp = fc["scored_open_deals"], fc["new_pipeline_forecast"]
    B, Cc = _block_b(scored, rb), _block_c(newp, rc)
    base = booked + B + Cc
    rows = [("Base case", "-", B, Cc)]
    for pct in (10, 20):
        rows.append((f"New pipeline creation {pct}% lower", "Block C scales with value created", B, Cc * (1 - pct / 100)))
    rows.append(("Win rates 10% lower (relative)", "Pre-PO conversion in B and all of C x 0.9", _block_b(scored, rb, 0.9), Cc * 0.9))
    for dd in (15, 30):
        sc2 = F.score_open_deals(d, sh, delay_days=dd)
        y2 = F.new_pipeline_forecast(F.new_pipeline_yield(d, delay_days=dd))
        rows.append((f"Sales cycles {dd} days longer", "Every remaining cycle and every new deal's close shifted", _block_b(sc2, rb), _block_c(y2, rc)))
    rows.append(("Average deal size 10% lower", "B (pre-PO) and C x 0.9", _block_b(scored, rb, 0.9), Cc * 0.9))
    e = scored[(scored["pod"] == "Enterprise Pod") & ~scored["stage"].isin(C.LATE_STAGES)]
    up = float((e["amount_inr"] * 0.05 * e["p_close_by_mar"]).sum() * rb)
    rows.append(("Enterprise win probability +5 points", "Pre-PO Enterprise deals, calibrated", B + up, Cc))
    rbmax = float(fc["backtest_block_b"]["realised_over_model"].max())
    rows.append(("Open pipeline converts like the best back-test", f"Pre-PO multiplier {rbmax:.3f} instead of {rb:.3f}", _block_b(scored, rbmax), Cc))
    out = pd.DataFrame(rows, columns=["case", "what changes", "block_b_inr", "block_c_inr"])
    out["fy27_landing_inr"] = booked + out["block_b_inr"] + out["block_c_inr"]
    out["change_vs_base_inr"] = out["fy27_landing_inr"] - base
    return out


# ============================================================================ plan reconciliation
def plan_reconciliation(fc: dict, plan: pd.DataFrame, fin: pd.DataFrame, stretch_cr: float = 350.0) -> tuple[pd.DataFrame, dict]:
    rb, rc = _calib(fc)
    booked = fin[(fin["month"] >= C.FY_START) & (fin["month"] <= C.SNAPSHOT_DATE)]["bookings_inr"].sum() / C.CR
    scored = fc["scored_open_deals"]
    B = _block_b(scored, rb) / C.CR
    Cc = _block_c(fc["new_pipeline_forecast"], rc) / C.CR
    base = booked + B + Cc
    rows = [("Booked Apr-Oct (finance ledger)", booked, "Actual"),
            ("+ Open pipeline converting by 31 Mar (block B)", B, "Forecast"),
            ("+ Deals not yet created that close by 31 Mar (block C)", Cc, "Forecast"),
            ("= Base forecast (existing business, no plan)", base, "Forecast")]
    for r in plan.itertuples():
        if abs(r.base_cr) > 1e-9:
            kind = "Assumed incremental (judgment)" if r.motion.startswith("M4") else "Expected incremental"
            rows.append(("+ " + r.motion.split(":")[0] + ": " + r.motion.split(":")[1].strip() if ":" in r.motion else "+ " + r.motion, r.base_cr, kind))
    mot = plan["base_cr"].sum()
    rows.append(("= Plan-adjusted forecast", base + mot, "Forecast + plan"))
    gap = stretch_cr - (base + mot)
    late = scored["stage"].isin(C.LATE_STAGES)
    early_raw = scored.loc[~late, MCOLS].sum().sum() / C.CR
    need_mult = rb + gap / early_raw
    rows.append(("+ Open pipeline converting better than the average back-test", gap, "Stretch assumption"))
    rows.append(("= Stretch", stretch_cr, "Stretch"))
    t = pd.DataFrame(rows, columns=["line", "inr_cr", "type"])
    bt = fc["backtest_block_b"]["realised_over_model"]
    info = {"stretch_gap_cr": gap, "pre_po_multiplier_needed": need_mult, "pre_po_multiplier_base": rb,
            "backtests_at_or_above": int((bt >= need_mult).sum()), "backtests": int(len(bt)), "early_raw_cr": early_raw}
    return t, info


def overlap_checks(d: pd.DataFrame, li: pd.DataFrame, ec_list: pd.DataFrame, products: pd.DataFrame) -> pd.DataFrame:
    """Evidence for the existing-client motion's incrementality haircut: how often
    would these clients have bought the same SKU / same pillar anyway?"""
    D = d[~d["is_excluded"]]
    pillar = products.set_index("sku_code")["pillar"]
    sku_r, pil_r = [], []
    for T in pd.to_datetime(["2025-10-31", "2025-12-31", "2026-02-28", "2026-04-30"]):
        clients = D[D["is_won"] & (D["booking_date"] <= T)]["account_id"].unique()
        fut = D[D["is_won"] & (D["create_date"] > T) & (D["booking_date"] <= T + pd.Timedelta(days=180)) & D["account_id"].isin(clients)]
        fl = li[li["deal_id"].isin(fut["deal_id"])].merge(fut[["deal_id", "account_id"]], on="deal_id")
        sku_r.append(fl.groupby("sku_code")["account_id"].nunique() / len(clients))
        pil_r.append(fut.groupby("pillar")["account_id"].nunique() / len(clients))
    sku = pd.concat(sku_r, axis=1).fillna(0).mean(axis=1)
    pil = pd.concat(pil_r, axis=1).fillna(0).mean(axis=1)
    same_sku = float(ec_list["lead_sku"].map(sku).fillna(0).mean())
    same_pil = float(ec_list["lead_sku"].map(pillar).map(pil).fillna(0).mean())
    return pd.DataFrame([
        {"check": "Organic purchase of the same lead SKU within 180 days (clients, 4 historical dates)", "rate": same_sku},
        {"check": "Organic purchase of anything in the lead SKU's pillar within 180 days", "rate": same_pil},
    ])


# ============================================================================ capacity vs pipeline
HIRE_PROB = {"Offer accepted": 0.9, "Interviewing": 0.5, "Open, no pipeline": 0.15, "On hold": 0.0}
RAMP = [0.0, 0.25, 0.5, 0.75, 1.0]


def hire_fte_by_month(hiring: pd.DataFrame) -> pd.Series:
    """Expected ramped FTE added by open requisitions, Nov-Mar (same rules as the workbook)."""
    out = pd.Series(0.0, index=F.MONTHS)
    for r in hiring.itertuples():
        st = r.planned_start_month
        if pd.isna(st):
            continue
        p = HIRE_PROB.get(r.status, 0.0)
        for m in F.MONTHS:
            k = (m.year - st.year) * 12 + m.month - st.month
            if k >= 0:
                out[m] += p * RAMP[min(k, 4)]
    return out


def capacity_vs_pipeline(targets: pd.DataFrame, reps: pd.DataFrame, fin: pd.DataFrame, fc_summary: pd.DataFrame,
                         hiring: pd.DataFrame | None = None) -> tuple[pd.DataFrame, dict]:
    t = targets.merge(reps[["rep_id", "exit_date"]], on="rep_id")
    t = t[t["exit_date"].isna() | (t["month"] <= t["exit_date"])]
    fte = t.groupby("month")["ramp_pct"].sum()
    bk = fin.groupby("month")["bookings_inr"].sum()
    hist = pd.DataFrame({"ramped_ae_months": fte, "bookings_inr": bk}).loc["2025-10-01":"2026-10-01"].dropna()
    hist["productivity_l_per_ae_month"] = hist["bookings_inr"] / hist["ramped_ae_months"] / C.LAKH
    fut_fte = fte.loc["2026-11-01":"2027-03-01"].sum()
    base = fc_summary[fc_summary["scenario"] == "base"]
    pipe_nm = float((base["open_pipeline_nov_mar"] + base["new_pipeline_nov_mar"]).sum())
    recent = hist.loc["2026-08-01":"2026-10-01"]
    recent_prod = float(recent["bookings_inr"].sum() / recent["ramped_ae_months"].sum() / C.LAKH)
    implied = pipe_nm / fut_fte / C.LAKH
    info = {"recent_productivity_l": recent_prod, "implied_productivity_l": implied, "future_ramped_ae_months_existing": float(fut_fte),
            "best_month_productivity_l": float(hist["productivity_l_per_ae_month"].max()),
            "best_month": str(hist["productivity_l_per_ae_month"].idxmax().date()),
            "months_at_or_above_implied": int((hist["productivity_l_per_ae_month"] >= implied).sum()),
            "trend_l_per_month": float(np.polyfit(np.arange(len(hist)), hist["productivity_l_per_ae_month"].values, 1)[0]),
            "pipeline_nov_mar_inr": pipe_nm}
    # three views of Nov-Mar output, built pod by pod exactly like the capacity workbook
    # (active AEs decaying at each pod's FY27 attrition, plus status-weighted ramped hires)
    g = info["trend_l_per_month"] / recent_prod          # relative monthly productivity growth, last 13 months
    ae = reps[reps["role"] == "Account Executive"]
    rt = t[(t["month"] >= "2026-08-01") & (t["month"] <= "2026-10-01")]
    rec_fin = fin[(fin["month"] >= "2026-08-01") & (fin["month"] <= "2026-10-01")].groupby("pod")["bookings_inr"].sum()
    flat = trend = 0.0
    hires_all = 0.0
    for pod in C.SELLING_PODS:
        act = int(((ae["pod"] == pod) & (ae["status"] == "Active")).sum())
        exits = int(((ae["pod"] == pod) & (ae["exit_date"] >= C.FY_START)).sum())
        attr = exits / ((act + exits / 2) * 7) if act else 0.0
        prod = rec_fin.get(pod, 0.0) / rt[rt["pod"] == pod]["ramp_pct"].sum()
        hires = hire_fte_by_month(hiring[hiring["pod"] == pod]) if hiring is not None else pd.Series(0.0, index=F.MONTHS)
        hires_all += hires.sum()
        for i, m in enumerate(F.MONTHS):
            f_ = act * (1 - attr) ** (i + 1) + hires[m]
            flat += f_ * prod
            trend += f_ * prod * (1 + g * (i + 2))
    booked = fin[(fin["month"] >= C.FY_START) & (fin["month"] <= C.SNAPSHOT_DATE)]["bookings_inr"].sum()
    info.update({"hire_ramped_ae_months": float(hires_all), "productivity_growth_per_month": g,
                 "capacity_flat_inr": flat, "capacity_trend_inr": trend,
                 "landing_capacity_flat_cr": (booked + flat) / C.CR, "landing_capacity_trend_cr": (booked + trend) / C.CR,
                 "landing_pipeline_cr": (booked + pipe_nm) / C.CR,
                 "implied_productivity_with_hires_l": pipe_nm / (fut_fte + hires_all) / C.LAKH})
    return hist.reset_index().rename(columns={"index": "month"}), info
