"""Diagnosis: the evidence tables behind the 3-5 findings that explain the gap.

Every claim carries its sample size (n) so the board can see how much data
sits behind it.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as C


def _closed_fy27(d):
    return d[~d["is_excluded"] & (d["is_won"] | d["is_lost"]) & (d["closed_date"] >= C.FY_START) & (d["closed_date"] <= C.SNAPSHOT_DATE)]


def target_vs_history(fin, plan, fc_summary):
    f = fin.groupby(["fiscal_year", "pod"])["bookings_inr"].sum().unstack(0)
    h2 = fin[(fin["month"] >= "2025-10-01") & (fin["month"] <= "2026-03-01")].groupby("pod")["bookings_inr"].sum() * 2
    p = plan.groupby(["fiscal_year", "pod"])["bookings_target_inr"].sum().unstack(0)
    base = fc_summary[fc_summary["scenario"] == "base"].set_index("pod")["fy27_landing"]
    out = pd.DataFrame({"fy26_actual": f["FY26"], "fy26_h2_annualised": h2, "fy27_target": p["FY27"],
                        "fy27_forecast_base": base})
    out.loc["Total"] = out.sum()
    out["target_x_fy26"] = out["fy27_target"] / out["fy26_actual"]
    out["target_x_h2_runrate"] = out["fy27_target"] / out["fy26_h2_annualised"]
    out["gap_to_target"] = out["fy27_forecast_base"] - out["fy27_target"]
    return out


def capacity_snapshot(reps, targets, plan, fin, hiring):
    ae = reps[reps["role"] == "Account Executive"]
    t = targets[(targets["month"] >= C.FY_START) & (targets["month"] <= "2027-03-01")]
    t_ytd = targets[(targets["month"] >= C.FY_START) & (targets["month"] <= "2026-10-01")]
    ytd = fin[fin["month"] >= C.FY_START].groupby("pod")["bookings_inr"].sum()
    out = pd.DataFrame({
        "active_aes": ae[ae["status"] == "Active"].groupby("pod").size(),
        "planned_aes": plan[plan["fiscal_year"] == "FY27"].groupby("pod")["planned_ae_headcount"].max(),
        "aes_exited_fy27": ae[ae["exit_date"] >= C.FY_START].groupby("pod").size(),
        "open_reqs": hiring[hiring["status"] != "On hold"].groupby("pod").size(),
        "fy27_target": plan[plan["fiscal_year"] == "FY27"].groupby("pod")["bookings_target_inr"].sum(),
        "fy27_quota_assigned": t.groupby("pod")["effective_quota_inr"].sum(),
        "ytd_bookings": ytd,
        "ytd_quota": t_ytd.groupby("pod")["effective_quota_inr"].sum(),
    }).fillna(0)
    out.loc["Total"] = out.sum()
    out["quota_coverage_of_target"] = out["fy27_quota_assigned"] / out["fy27_target"]
    out["ytd_quota_attainment"] = out["ytd_bookings"] / out["ytd_quota"]
    out["bookings_per_ae_month"] = out["ytd_bookings"] / out["active_aes"] / 7
    return out


def channel_economics(d, campaigns):
    D = d[~d["is_excluded"]]
    c = _closed_fy27(d)
    w = D[D["is_won"]]
    camp = campaigns.set_index("campaign_id")
    by_c = camp[["campaign_name", "campaign_type", "spend_inr"]].join(
        w.groupby("campaign_id")["amount_inr"].sum().rename("won_inr_lifetime")).join(
        D[D["is_won"] | D["is_lost"]].groupby("campaign_id")["is_won"].agg(["mean", "size"]).rename(columns={"mean": "win_rate", "size": "closed_n"}))
    by_c["won_per_rupee_spent"] = by_c["won_inr_lifetime"] / by_c["spend_inr"]
    by_ch = c.groupby("channel").agg(closed_n=("deal_id", "size"), win_rate=("is_won", "mean"),
                                     won_inr=("amount_inr", lambda s: s[c.loc[s.index, "is_won"]].sum()))
    wf = w[(w["booking_date"] >= C.FY_START)]
    by_ch["median_cycle_days"] = (wf["booking_date"] - wf["create_date"]).dt.days.groupby(wf["channel"]).median()
    by_ch["share_of_closed"] = by_ch["closed_n"] / by_ch["closed_n"].sum()
    spend = camp.groupby(camp["campaign_type"].map(C.CAMPAIGN_TYPE_TO_CHANNEL))["spend_inr"].sum()
    by_ch["programme_spend_inr"] = spend
    by_ch["share_of_spend"] = by_ch["programme_spend_inr"] / spend.sum()
    return by_c.reset_index(), by_ch.sort_values("won_inr", ascending=False)


def speed_to_lead(leads):
    nj = leads[~leads["is_junk"]].copy()
    nj["response_band"] = pd.cut(nj["first_response_minutes"], [-1, 15, 60, 240, 1440, 1e9],
                                 labels=["<15 min", "15-60 min", "1-4 h", "4-24 h", "> 1 day"])
    t = nj.groupby("response_band", observed=False).agg(leads=("lead_id", "size"),
                                                        conversion=("lead_status", lambda s: (s == "Converted").mean()))
    summary = {"leads_total": len(leads), "junk_leads": int(leads["is_junk"].sum()),
               "genuine_leads_unassigned": int(nj["assigned_sdr_id"].isna().sum()),
               "median_response_min": float(nj["first_response_minutes"].median()),
               "share_over_4h": float((nj["first_response_minutes"] > 240).mean())}
    return t, summary


def discount_vs_win(d):
    c = d[~d["is_excluded"] & (d["is_won"] | d["is_lost"]) & (d["closed_date"] >= "2025-10-01")]
    c = c.assign(band=pd.cut(c["discount_pct"], [-1, 0, 10, 15, 100], labels=["0%", "5-10%", "15%", "20%+"]))
    return c.groupby("band", observed=False).agg(closed_n=("deal_id", "size"), win_rate=("is_won", "mean"))


def loss_reasons(d):
    l = d[~d["is_excluded"] & d["is_lost"] & (d["closed_date"] >= C.FY_START)]
    t = l["lost_reason_clean"].fillna("(blank)").value_counts().rename("deals").to_frame()
    t["share"] = t["deals"] / t["deals"].sum()
    return t


def crq_whitespace(crq):
    q = crq[crq["is_latest"]]
    ins = q[q["cyber_insurance_in_place"] == "Yes"]
    rows = [
        ("No cyber insurance", (q["cyber_insurance_in_place"] == "No").sum()),
        ("Insured but sum insured below modelled annual loss", (ins["cyber_sum_insured_inr_cr"] < ins["estimated_annual_loss_inr_cr"]).sum()),
        ("No incident-response retainer", (q["ir_retainer_in_place"] == "No").sum()),
        ("VAPT older than 12 months or never done", (q["last_vapt_date"].isna() | (q["last_vapt_date"] < C.SNAPSHOT_DATE - pd.DateOffset(months=12))).sum()),
        ("No 24x7 monitoring (none or business hours only)", (q["soc_monitoring"].isna() | q["soc_monitoring"].eq("In-house, business hours")).sum()),
        ("AI tools in production without an AI governance policy", ((q["ai_tools_in_production"] == "Yes") & (q["ai_governance_policy"] == "No")).sum()),
        ("MFA coverage below 70%", (q["mfa_coverage_pct"] < 70).sum()),
        ("Backup restore not tested in 12 months", (q["backup_restore_tested_12m"] == "No").sum()),
        ("No security certification held", q["certifications_held"].isna().sum()),
    ]
    t = pd.DataFrame(rows, columns=["gap", "clients"])
    t["share_of_crq_clients"] = t["clients"] / len(q)
    return t, len(q)


def ownership_risk(d):
    o = d[d["is_open"] & ~d["is_excluded"]]
    return pd.DataFrame([
        {"issue": "Open deals owned by reps who have left", "deals": int(o["owner_inactive"].sum()), "inr": o.loc[o["owner_inactive"], "amount_inr"].sum()},
        {"issue": "Open deals with no owner", "deals": int(o["owner_missing"].sum()), "inr": o.loc[o["owner_missing"], "amount_inr"].sum()},
        {"issue": "Open deals owned by an SDR / pod manager", "deals": int(o["owner_not_ae"].sum()), "inr": o.loc[o["owner_not_ae"], "amount_inr"].sum()},
    ])
