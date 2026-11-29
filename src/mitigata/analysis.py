"""State of the business and the CRM-vs-truth bridges (Part A, slides 2-4).

Every headline number is produced here from the cleaned layer, next to the
number the raw CRM would report, and the difference is attributed deal by deal
to a named cause so that the bridge sums exactly.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as C

YTD = (C.FY_START, C.SNAPSHOT_DATE)
FIX_LABEL = {
    "gst_included": "Amount included 18% GST",
    "entered_in_lakhs": "Amount typed in lakhs",
    "extra_two_zeros": "Amount had two extra zeros",
    "placeholder": "Placeholder amount (1 / 100 / 1L / 10L)",
    "amount_blank": "Blank amount, valued from line items",
    "mismatch_other": "Other amount mismatch",
}


def _in(s: pd.Series, lo, hi) -> pd.Series:
    return (s >= lo) & (s <= hi)


# ============================================================================ bookings
def bookings_bridge(d: pd.DataFrame, fin: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """CRM closed-won report (FY27 YTD)  ->  clean bookings  ->  finance ledger."""
    crm_set = d["stage"].eq("Closed Won") & _in(d["close_date"], *YTD)
    clean_set = d["is_won"] & ~d["is_excluded"] & _in(d["booking_date"], *YTD)
    x = d[crm_set | clean_set].copy()
    x["crm_val"] = np.where(crm_set[x.index], x["amount_crm_inr"].fillna(0), 0.0)
    x["clean_val"] = np.where(clean_set[x.index], x["amount_inr"].fillna(0), 0.0)
    x["delta"] = x["clean_val"] - x["crm_val"]

    def cause(r):
        if crm_set[r.name] and not clean_set[r.name]:
            if r["exclusion_reason"]:
                return {"duplicate": "Duplicate deal removed", "test account": "Test account removed",
                        "shell record": "Shell record removed"}[r["exclusion_reason"]]
            return "Booking date moved out of FY27 (stage history)"
        if clean_set[r.name] and not crm_set[r.name]:
            return "Booking date moved into FY27 (stage history)"
        return FIX_LABEL.get(r["amount_fix"], "Rounding (line-item recompute)")

    x["cause"] = x.apply(cause, axis=1)
    steps = (x.groupby("cause").agg(deals=("deal_id", "size"), inr=("delta", "sum"))
             .query("abs(inr) > 0.5").sort_values("inr"))
    crm_total = x["crm_val"].sum()
    clean_total = x["clean_val"].sum()
    fin_total = fin.loc[_in(fin["month"], *YTD), "bookings_inr"].sum()
    rows = [{"step": "CRM closed-won report (FY27 to 31 Oct)", "inr": crm_total, "deals": int(crm_set.sum()), "kind": "total"}]
    rows += [{"step": k, "inr": v.inr, "deals": int(v.deals), "kind": "delta"} for k, v in steps.iterrows()]
    rows += [{"step": "Clean CRM bookings", "inr": clean_total, "deals": int(clean_set.sum()), "kind": "total"},
             {"step": "Timing / pod-credit residual vs ledger", "inr": fin_total - clean_total, "deals": 0, "kind": "delta"},
             {"step": "Finance ledger bookings (the number we stand behind)", "inr": fin_total,
              "deals": int(fin.loc[_in(fin['month'], *YTD), 'booked_deals'].sum()), "kind": "total"}]
    bridge = pd.DataFrame(rows)
    bridge["inr_cr"] = (bridge["inr"] / C.CR).round(2)
    return bridge, x


def bookings_by_pod(d: pd.DataFrame, fin: pd.DataFrame, plan: pd.DataFrame) -> pd.DataFrame:
    crm = d[d["stage"].eq("Closed Won") & _in(d["close_date"], *YTD)].groupby("pod_crm")["amount_crm_inr"].sum()
    cl = d[d["is_won"] & ~d["is_excluded"] & _in(d["booking_date"], *YTD)]
    clean = cl.groupby("pod")["amount_inr"].sum()
    f = fin[_in(fin["month"], *YTD)].groupby("pod")[["bookings_inr", "booked_deals"]].sum()
    fy = plan[plan["fiscal_year"] == "FY27"].copy()
    # YTD plan = Q1 + Q2 + one third of Q3
    fy["ytd_w"] = fy["quarter"].map({"Q1": 1.0, "Q2": 1.0, "Q3": 1 / 3, "Q4": 0.0})
    p_ytd = (fy["bookings_target_inr"] * fy["ytd_w"]).groupby(fy["pod"]).sum()
    p_full = fy.groupby("pod")["bookings_target_inr"].sum()
    out = pd.DataFrame({"crm_reported": crm, "clean_crm": clean, "finance_ledger": f["bookings_inr"],
                        "deals": f["booked_deals"], "plan_ytd": p_ytd, "plan_fy": p_full}).fillna(0)
    out.loc["Total"] = out.sum()
    out["attainment_ytd"] = out["finance_ledger"] / out["plan_ytd"]
    out["remaining_to_target"] = out["plan_fy"] - out["finance_ledger"]
    return out


# ============================================================================ pipeline
def pipeline_bridge(d: pd.DataFrame, ps: pd.DataFrame) -> pd.DataFrame:
    """CRM pipeline report at 31 Oct  ->  clean open pipeline  ->  live  ->  closable in FY27."""
    rep = ps[ps["snapshot_date"] == C.SNAPSHOT_DATE]
    crm_total = rep["open_value_inr"].sum()
    o = d[d["is_open"]].copy()
    in_report = o[~o["is_shell"]]
    rebuilt = in_report["amount_crm_inr"].fillna(0).sum()
    rows = [{"step": "CRM pipeline report, 31 Oct", "inr": crm_total, "deals": int(rep["open_deals"].sum()), "kind": "total"}]
    if abs(rebuilt - crm_total) > 0.5:
        rows.append({"step": "Report vs deal table timing", "inr": rebuilt - crm_total, "deals": 0, "kind": "delta"})
    keep = in_report[~in_report["is_excluded"]]
    labels = {**FIX_LABEL, "placeholder_no_lines": "Placeholder with no line items (value unknown)",
              "no_value": "No amount and no line items", "no_line_items": "No line items (amount kept)",
              "ok": "Rounding (line-item recompute)"}
    order = list(FIX_LABEL) + [k for k in labels if k not in FIX_LABEL]
    for k in order:
        m = keep["amount_fix"] == k
        v = (keep.loc[m, "amount_inr"].fillna(0) - keep.loc[m, "amount_crm_inr"].fillna(0)).sum()
        if abs(v) > 0.5:
            rows.append({"step": labels[k], "inr": v, "deals": int(m.sum()), "kind": "delta"})
    for reason, lab in [("duplicate", "Duplicate deals removed"), ("test account", "Test accounts removed")]:
        m = in_report["exclusion_reason"] == reason
        if m.any():
            rows.append({"step": lab, "inr": -in_report.loc[m, "amount_crm_inr"].fillna(0).sum(), "deals": int(m.sum()), "kind": "delta"})
    rows.append({"step": "Clean open pipeline", "inr": keep["amount_inr"].fillna(0).sum(), "deals": len(keep), "kind": "total"})
    st = keep["is_stale"]
    rows.append({"step": "Stale deals (2+ of: close date past, no activity 45d, stuck)", "inr": -keep.loc[st, "amount_inr"].fillna(0).sum(),
                 "deals": int(st.sum()), "kind": "delta"})
    live = keep[~st]
    rows.append({"step": "Live pipeline", "inr": live["amount_inr"].fillna(0).sum(), "deals": len(live), "kind": "total"})
    late = live["close_date"] > C.FY_END
    rows.append({"step": "Expected close after 31 Mar 2027", "inr": -live.loc[late, "amount_inr"].fillna(0).sum(),
                 "deals": int(late.sum()), "kind": "delta"})
    fy = live[~late]
    rows.append({"step": "Live pipeline closable in FY27", "inr": fy["amount_inr"].fillna(0).sum(), "deals": len(fy), "kind": "total"})
    b = pd.DataFrame(rows)
    b["inr_cr"] = (b["inr"] / C.CR).round(2)
    return b


def pipeline_by_pod(d: pd.DataFrame, ps: pd.DataFrame) -> pd.DataFrame:
    rep = ps[ps["snapshot_date"] == C.SNAPSHOT_DATE].groupby("pod")["open_value_inr"].sum()
    o = d[d["is_open"] & ~d["is_excluded"]]
    out = pd.DataFrame({
        "crm_reported": rep,
        "clean_open": o.groupby("pod")["amount_inr"].sum(),
        "live": o[~o["is_stale"]].groupby("pod")["amount_inr"].sum(),
        "live_fy27": o[~o["is_stale"] & (o["close_date"] <= C.FY_END)].groupby("pod")["amount_inr"].sum(),
        "late_stage_po_in_hand": o[o["stage"].isin(C.LATE_STAGES)].groupby("pod")["amount_inr"].sum(),
    }).fillna(0)
    out.loc["Total"] = out.sum()
    out["stale_share"] = 1 - out["live"] / out["clean_open"]
    return out


# ============================================================================ win rate / cycle
def win_rates(d: pd.DataFrame) -> pd.DataFrame:
    raw = d[d["stage"].isin(["Closed Won", "Closed Lost"]) & _in(d["close_date"], *YTD)]
    crm = raw.groupby("pod_crm")["stage"].apply(lambda s: (s == "Closed Won").mean())
    crm.loc["Total"] = (raw["stage"] == "Closed Won").mean()
    c = d[~d["is_excluded"] & (d["is_won"] | d["is_lost"]) & _in(d["closed_date"], *YTD)]

    def agg(g):
        return pd.Series({"closed_deals": len(g), "won": int(g["is_won"].sum()),
                          "win_rate_count": g["is_won"].mean(),
                          "win_rate_value": g.loc[g["is_won"], "amount_inr"].sum() / g["amount_inr"].sum()})

    out = c.groupby("pod").apply(agg)
    out.loc["Total"] = agg(c)
    out.insert(0, "crm_win_rate", crm)
    return out


def win_rate_by(d: pd.DataFrame, col: str) -> pd.DataFrame:
    c = d[~d["is_excluded"] & (d["is_won"] | d["is_lost"]) & _in(d["closed_date"], *YTD)]
    return (c.groupby(col).agg(closed_deals=("deal_id", "size"), win_rate=("is_won", "mean"),
                               won_inr=("amount_inr", lambda s: s[c.loc[s.index, "is_won"]].sum()))
            .sort_values("won_inr", ascending=False))


def sales_cycle(d: pd.DataFrame) -> pd.DataFrame:
    raw = d[d["stage"].eq("Closed Won") & _in(d["close_date"], *YTD)]
    raw_c = (raw["close_date"] - raw["create_date"]).dt.days
    w = d[d["is_won"] & ~d["is_excluded"] & _in(d["booking_date"], *YTD)]
    w = w.assign(cycle=(w["booking_date"] - w["create_date"]).dt.days)
    out = w.groupby("pod")["cycle"].agg(median_days="median", p75_days=lambda s: s.quantile(0.75), deals="size")
    out.loc["Total"] = [w["cycle"].median(), w["cycle"].quantile(0.75), len(w)]
    out.insert(0, "crm_mean_days", raw.assign(c=raw_c).groupby("pod_crm")["c"].mean())
    out.loc["Total", "crm_mean_days"] = raw_c.mean()
    return out


# ============================================================================ collections
def collections(inv: pd.DataFrame, d: pd.DataFrame) -> pd.DataFrame:
    pod = d.set_index("deal_id")["pod"]
    i = inv[_in(inv["invoice_date"], *YTD)].copy()
    i["pod"] = i["deal_id"].map(pod)

    def agg(g):
        billed = g["amount_inr"].sum()
        paid = g.loc[g["status"] == "Paid", "amount_inr"].sum()
        return pd.Series({"invoiced": billed, "collected": paid, "collection_rate": paid / billed if billed else np.nan,
                          "overdue": g.loc[g["status"] == "Overdue", "amount_inr"].sum(),
                          "open_not_due": g.loc[g["status"] == "Open", "amount_inr"].sum(),
                          "avg_days_to_pay": g["days_to_pay"].mean()})

    out = i.groupby("pod").apply(agg)
    out.loc["Total"] = agg(i)
    # booked but never invoiced
    won = d[d["is_won"] & ~d["is_excluded"] & _in(d["booking_date"], *YTD)]
    not_inv = won[~won["deal_id"].isin(inv["deal_id"])]
    out["won_not_invoiced"] = not_inv.groupby("pod")["amount_inr"].sum()
    out.loc["Total", "won_not_invoiced"] = not_inv["amount_inr"].sum()
    return out


def finance_cell_match(d: pd.DataFrame, fin: pd.DataFrame) -> pd.DataFrame:
    """Validation that the clean layer reproduces the ledger: pod x month."""
    w = d[d["is_won"] & ~d["is_excluded"] & _in(d["booking_date"], *YTD)]
    g = w.groupby(["booking_month", "pod"]).agg(clean_deals=("deal_id", "size"), clean_inr=("amount_inr", "sum"))
    f = fin[_in(fin["month"], *YTD)].groupby(["month", "pod"])[["booked_deals", "bookings_inr"]].sum()
    f.index.names = ["booking_month", "pod"]
    j = f.join(g, how="outer").fillna(0)
    j["diff_inr"] = j["bookings_inr"] - j["clean_inr"]
    return j.reset_index()


def forecast_accuracy(fs: pd.DataFrame, fin: pd.DataFrame) -> pd.DataFrame:
    """How good is the reps' Commit call?  Commit on day 1 vs what finance booked that month."""
    f = fs.groupby("snapshot_date")[["commit_inr", "best_case_inr", "open_pipeline_inr"]].sum()
    a = fin.groupby("month")["bookings_inr"].sum()
    f["actual"] = a.reindex(f.index)
    f = f.dropna()
    f["actual_vs_commit"] = f["actual"] / f["commit_inr"]
    f["actual_vs_best_case"] = f["actual"] / f["best_case_inr"]
    return f
