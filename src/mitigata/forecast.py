"""FY27 landing forecast: base, low and high, by pod and by month (Nov-Mar).

Method (three blocks, each recomputable from the files written to outputs/):

  FY27 landing = A. booked to date (finance ledger, Apr-Oct)
               + B. open pipeline that will convert by 31 Mar
               + C. bookings from deals not yet created on 31 Oct

B. Open pipeline -- survival-conditioned stage conversion.
   For an open deal at stage S that has already sat in S for `a` days we look at
   every closed deal in the last 13 months that also sat in S for at least `a`
   days.  The share of those that were won is the deal's win probability, and the
   days those winners still needed to close (after day `a`) give the month it
   lands.  Ageing is therefore priced in from evidence, not from a CRM default
   probability.  Pod-specific cohorts are used when they hold >= 30 deals.

C. New pipeline -- for three reference dates (31 Mar, 30 Apr, 31 May 2026) we
   measure what deals created *after* that date booked in each of the next five
   months.  That yield is scaled by how much more pipeline each pod is creating
   now (Aug-Oct 2026) than it was in the three months before the reference date.

Calibration (back-test)
  Both blocks are re-run as of seven earlier month-ends using only what was
  known on that date, and compared with what actually booked.
  B over-called by 14-28% (survivor bias: the history only contains deals that
  have already closed, which skews fast).  B (pre-PO stages) is multiplied by the
  realised / predicted ratio.  PO-in-hand stages are not scaled: they convert ~100%.
  C under-called by ~20-26% (new deals are converting faster as the business
  scales).  C is multiplied by its realised / predicted ratio.

Range
  Base: mean back-test ratio for B and for C; stale pipeline included.
  Low : worst back-test ratio for B, stale pipeline contributes nothing, and C
        gets growth credit only (the recent speed-up in new-deal conversion stops).
  High: best back-test ratio for B, best reference window and best ratio for C.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as C

HISTORY_FROM = pd.Timestamp("2025-10-01")      # 13 months of closed deals
MIN_COHORT = 30
REF_DATES = [pd.Timestamp("2026-03-31"), pd.Timestamp("2026-04-30"), pd.Timestamp("2026-05-31")]
MONTHS = list(C.REMAINING_MONTHS)


# ============================================================================ block B
def _history(d: pd.DataFrame, sh: pd.DataFrame) -> pd.DataFrame:
    closed = d[~d["is_excluded"] & (d["is_won"] | d["is_lost"]) & (d["closed_date"] >= HISTORY_FROM)]
    h = sh.merge(closed[["deal_id", "pod", "is_won", "closed_date"]], on="deal_id")
    h = h[h["stage"].isin(C.OPEN_STAGES)].copy()
    h["days_in_stage"] = (h["exited_date"].fillna(h["closed_date"]) - h["entered_date"]).dt.days.clip(lower=0)
    h["days_entry_to_close"] = (h["closed_date"] - h["entered_date"]).dt.days.clip(lower=0)
    return h


def score_open_deals(d: pd.DataFrame, sh: pd.DataFrame, delay_days: int = 0) -> pd.DataFrame:
    """delay_days > 0 stretches every remaining cycle (sensitivity only)."""
    h = _history(d, sh)
    by_stage = {s: g for s, g in h.groupby("stage")}
    o = d[d["is_open"] & ~d["is_excluded"] & d["amount_inr"].notna()].copy()
    o["age"] = o["stage_age_days"].clip(lower=0)
    month_edges = [(m - C.SNAPSHOT_DATE).days for m in MONTHS] + [(C.FY_END - C.SNAPSHOT_DATE).days + 1]
    rows = []
    for _, r in o.iterrows():
        g = by_stage.get(r["stage"])
        coh = g[g["days_in_stage"] >= r["age"]]
        basis = "all pods"
        cp = coh[coh["pod"] == r["pod"]]
        if len(cp) >= MIN_COHORT:
            coh, basis = cp, "pod"
        n = len(coh)
        p = coh["is_won"].mean() if n else 0.0
        winners = coh[coh["is_won"]]
        rem = (winners["days_entry_to_close"] - r["age"]).clip(lower=0).to_numpy() + delay_days
        if len(rem) == 0:
            shares = np.zeros(len(MONTHS))
            p_in_fy = 0.0
        else:
            # first month starts on day 1 after snapshot
            edges = np.array(month_edges, dtype=float)
            hist = np.array([((rem >= edges[i]) & (rem < edges[i + 1])).mean() for i in range(len(MONTHS))])
            # anything that would close "today or earlier" lands in November
            hist[0] += (rem < edges[0]).mean()
            shares = hist
            p_in_fy = shares.sum()
        row = {"deal_id": r["deal_id"], "pod": r["pod"], "stage": r["stage"], "age_days": r["age"],
               "amount_inr": r["amount_inr"], "is_stale": r["is_stale"], "cohort_basis": basis, "cohort_n": n,
               "p_win": p, "p_close_by_mar": p_in_fy, "expected_fy27_inr": r["amount_inr"] * p * p_in_fy,
               "crm_weighted_inr": r["amount_inr"] * r["crm_default_prob"] * (r["close_date"] <= C.FY_END if pd.notna(r["close_date"]) else 0)}
        for m, s in zip(MONTHS, shares):
            row[m.strftime("%b-%y")] = r["amount_inr"] * p * s
        rows.append(row)
    return pd.DataFrame(rows)


# ============================================================================ block C
def new_pipeline_yield(d: pd.DataFrame, delay_days: int = 0) -> pd.DataFrame:
    w = d[d["is_won"] & ~d["is_excluded"]]
    created = d[~d["is_excluded"]]
    recent = created[(created["create_date"] > C.SNAPSHOT_DATE - pd.DateOffset(months=3))].groupby("pod")["amount_inr"].sum()
    rows = []
    for s in REF_DATES:
        before = created[(created["create_date"] > s - pd.DateOffset(months=3)) & (created["create_date"] <= s)].groupby("pod")["amount_inr"].sum()
        growth = (recent / before).fillna(1.0)
        for k in range(1, 6):
            m0 = s + pd.Timedelta(days=1) + pd.DateOffset(months=k - 1)
            m1 = m0 + pd.DateOffset(months=1)
            bd = w["booking_date"] + pd.Timedelta(days=delay_days)
            sel = w[(w["create_date"] > s) & (bd >= m0) & (bd < m1)]
            y = sel.groupby("pod")["amount_inr"].sum()
            for pod in C.SELLING_PODS:
                rows.append({"ref_date": s.date(), "k": k, "pod": pod, "yield_inr": y.get(pod, 0.0),
                             "growth": growth.get(pod, 1.0), "yield_scaled_inr": y.get(pod, 0.0) * growth.get(pod, 1.0)})
    return pd.DataFrame(rows)


def new_pipeline_forecast(y: pd.DataFrame) -> pd.DataFrame:
    base = y.groupby(["pod", "k"])["yield_scaled_inr"].mean().unstack()
    low = y.groupby(["pod", "k"])["yield_inr"].mean().unstack()
    best_ref = y.groupby("ref_date")["yield_scaled_inr"].sum().idxmax()
    high = y[y["ref_date"] == best_ref].set_index(["pod", "k"])["yield_scaled_inr"].unstack()
    out = []
    for name, t in [("base", base), ("low", low), ("high", high)]:
        t = t.copy()
        t.columns = [m.strftime("%b-%y") for m in MONTHS]
        t["scenario"] = name
        out.append(t.reset_index())
    return pd.concat(out, ignore_index=True)


# ============================================================================ calibration
BACKTEST_DATES = pd.to_datetime(["2026-01-31", "2026-02-28", "2026-03-31", "2026-04-30",
                                 "2026-05-31", "2026-06-30", "2026-07-31"])


def calibrate_block_b(d: pd.DataFrame, sh: pd.DataFrame) -> pd.DataFrame:
    rows = [backtest(d, sh, a, 3) for a in BACKTEST_DATES]
    t = pd.DataFrame(rows)
    t["realised_over_model"] = t["actual_inr"] / t["model_pred_inr"]
    t["realised_over_crm_weighted"] = t["actual_inr"] / t["crm_weighted_all_open_inr"]
    return t


def calibrate_block_c(d: pd.DataFrame) -> pd.DataFrame:
    """Same construction as the live block C (reference dates 5-7 months before the
    as-of date, scaled by pipeline-creation growth), re-run at three earlier dates."""
    w = d[d["is_won"] & ~d["is_excluded"]]
    cr = d[~d["is_excluded"]]

    def yld(s):
        return w[(w["create_date"] > s) & (w["booking_date"] > s) & (w["booking_date"] <= s + pd.DateOffset(months=5))]["amount_inr"].sum()

    rows = []
    for asof in pd.to_datetime(["2026-03-31", "2026-04-30", "2026-05-31"]):
        refs = [asof - pd.DateOffset(months=k) + pd.offsets.MonthEnd(0) for k in (7, 6, 5)]
        recent = cr[(cr["create_date"] > asof - pd.DateOffset(months=3)) & (cr["create_date"] <= asof)]["amount_inr"].sum()
        preds = []
        for s in refs:
            before = cr[(cr["create_date"] > s - pd.DateOffset(months=3)) & (cr["create_date"] <= s)]["amount_inr"].sum()
            preds.append(yld(s) * recent / before)
        rows.append({"as_of": asof.date(), "model_pred_inr": float(np.mean(preds)), "actual_inr": yld(asof)})
    t = pd.DataFrame(rows)
    t["realised_over_model"] = t["actual_inr"] / t["model_pred_inr"]
    return t


# ============================================================================ assemble
def build(d: pd.DataFrame, sh: pd.DataFrame, fin: pd.DataFrame) -> dict[str, pd.DataFrame]:
    mcols = [m.strftime("%b-%y") for m in MONTHS]
    scored = score_open_deals(d, sh)
    y = new_pipeline_yield(d)
    newp = new_pipeline_forecast(y)
    bt_b = calibrate_block_b(d, sh)
    bt_c = calibrate_block_c(d)
    rb = bt_b["realised_over_model"]
    rc = bt_c["realised_over_model"]
    booked = fin[(fin["month"] >= C.FY_START) & (fin["month"] <= C.SNAPSHOT_DATE)].groupby("pod")["bookings_inr"].sum()

    def pipeline_block(mult: float, include_stale: bool) -> pd.DataFrame:
        s = scored if include_stale else scored[~scored["is_stale"]]
        t = s.groupby("pod")[mcols].sum()
        # calibration applies to pre-PO stages; PO-in-hand stages convert at ~100% and are left alone
        late = s["stage"].isin(C.LATE_STAGES)
        t_late = s[late].groupby("pod")[mcols].sum().reindex(t.index).fillna(0)
        t_early = t - t_late
        return (t_late + (t_early * mult).clip(lower=0)).reindex(C.SELLING_PODS).fillna(0)

    # scenario -> (block B multiplier, include stale, block C source scenario, block C multiplier)
    scen = {"base": (rb.mean(), True, "base", rc.mean()),
            "low": (rb.min(), False, "base", 1.0),
            "high": (rb.max(), True, "high", rc.max())}
    monthly, summary = [], []
    for name, (mult, stale, csrc, cmult) in scen.items():
        pb = pipeline_block(mult, stale)
        nb = newp[newp["scenario"] == csrc].set_index("pod")[mcols].reindex(C.SELLING_PODS).fillna(0) * cmult
        tot = pb + nb
        for pod in C.SELLING_PODS:
            for mc in mcols:
                monthly.append({"scenario": name, "pod": pod, "month": mc, "from_open_pipeline": pb.at[pod, mc],
                                "from_new_pipeline": nb.at[pod, mc], "total": tot.at[pod, mc]})
            summary.append({"scenario": name, "pod": pod, "booked_ytd": booked.get(pod, 0.0),
                            "open_pipeline_nov_mar": pb.loc[pod].sum(), "new_pipeline_nov_mar": nb.loc[pod].sum()})
    summary = pd.DataFrame(summary)
    summary["fy27_landing"] = summary[["booked_ytd", "open_pipeline_nov_mar", "new_pipeline_nov_mar"]].sum(axis=1)
    params = pd.DataFrame([
        {"parameter": "History window for conversion", "value": f"closed {HISTORY_FROM.date()} to {C.SNAPSHOT_DATE.date()}"},
        {"parameter": "Min cohort size for pod-specific conversion", "value": MIN_COHORT},
        {"parameter": "Block B calibration - base (mean realised/model, 7 back-tests)", "value": round(rb.mean(), 3)},
        {"parameter": "Block B calibration - low (worst back-test)", "value": round(rb.min(), 3)},
        {"parameter": "Block B calibration - high (best back-test)", "value": round(rb.max(), 3)},
        {"parameter": "Block C calibration - base (mean realised/model, 3 back-tests)", "value": round(rc.mean(), 3)},
        {"parameter": "Block C calibration - low (growth credit only)", "value": 1.0},
        {"parameter": "Block C calibration - high (best back-test)", "value": round(rc.max(), 3)},
        {"parameter": "Low case excludes stale pipeline", "value": True},
        {"parameter": "New-pipeline reference dates", "value": ", ".join(str(r.date()) for r in REF_DATES)},
    ])
    return {"scored_open_deals": scored, "new_pipeline_yield": y, "new_pipeline_forecast": newp,
            "forecast_monthly": pd.DataFrame(monthly), "forecast_summary": summary, "forecast_parameters": params,
            "backtest_block_b": bt_b, "backtest_block_c": bt_c}


def backtest(d: pd.DataFrame, sh: pd.DataFrame, as_of: pd.Timestamp, horizon_months: int = 3) -> dict:
    """Re-run block B as of an earlier date using only information available then,
    and compare to what actually booked from that pipeline in the next N months."""
    # deals open at as_of: created on/before as_of and not closed by as_of
    dd = d[~d["is_excluded"] & (d["create_date"] <= as_of)].copy()
    closed_by = dd["closed_date"].notna() & (dd["closed_date"] <= as_of) & (dd["is_won"] | dd["is_lost"])
    dd = dd[~closed_by & dd["amount_inr"].notna()]
    shx = sh[sh["entered_date"] <= as_of]
    cur = shx.sort_values("entered_date").groupby("deal_id").tail(1).set_index("deal_id")
    dd = dd[dd["deal_id"].isin(cur.index)]
    dd["stage"] = dd["deal_id"].map(cur["stage"])
    # pre-PO stages only: that is the part of block B the calibration is applied to
    dd = dd[dd["stage"].isin(C.OPEN_STAGES) & ~dd["stage"].isin(C.LATE_STAGES)]
    dd["age"] =(as_of - dd["deal_id"].map(cur["entered_date"])).dt.days
    # history known at as_of
    hist_closed = d[~d["is_excluded"] & (d["is_won"] | d["is_lost"]) & (d["closed_date"] <= as_of) &
                    (d["closed_date"] >= as_of - pd.DateOffset(months=13))]
    h = sh.merge(hist_closed[["deal_id", "is_won", "closed_date"]], on="deal_id")
    h = h[h["stage"].isin(C.OPEN_STAGES)]
    h["dis"] = (h["exited_date"].fillna(h["closed_date"]) - h["entered_date"]).dt.days.clip(lower=0)
    h["dtc"] = (h["closed_date"] - h["entered_date"]).dt.days.clip(lower=0)
    end = as_of + pd.DateOffset(months=horizon_months)
    hz = (end - as_of).days
    pred = 0.0
    for _, r in dd.iterrows():
        g = h[(h["stage"] == r["stage"]) & (h["dis"] >= r["age"])]
        if not len(g):
            continue
        wn = g[g["is_won"]]
        p_t = ((wn["dtc"] - r["age"]).clip(lower=0) <= hz).mean() if len(wn) else 0
        pred += r["amount_inr"] * g["is_won"].mean() * p_t
    actual = d[d["deal_id"].isin(dd["deal_id"]) & d["is_won"] & (d["booking_date"] > as_of) & (d["booking_date"] <= end)]["amount_inr"].sum()
    crm_w = (dd["amount_inr"] * dd["stage"].map(C.CRM_STAGE_PROBABILITY)).sum()
    return {"as_of": as_of.date(), "horizon_months": horizon_months, "open_deals": len(dd),
            "model_pred_inr": pred, "actual_inr": actual, "crm_weighted_all_open_inr": crm_w}
