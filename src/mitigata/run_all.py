"""One command for the whole submission:

    python -m mitigata.run_all --raw data/raw/<export>.xlsx [--llm]

Writes
  data/clean/                cleaned tables + dq_log.csv
  outputs/part_a/            bridges, state of the business, forecast, diagnosis evidence, headline.json
  outputs/part_b/            plan on a page, target lists, capacity model inputs
  outputs/part_c/            the executed existing-client motion (see motion/run.py)
  outputs/Capacity_and_Target_Model.xlsx
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import pandas as pd

import math

from . import analysis as A, clean as CL, config as C, diagnosis as G, forecast as F, plan as PL, reconcile as RC
from .motion import run as MR


def _w(df: pd.DataFrame, path: Path, index: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=index)


def run(raw: str, root: str = ".", use_llm: bool = False) -> dict:
    t0 = time.time()
    root = Path(root)
    pa, pb = root / "outputs" / "part_a", root / "outputs" / "part_b"
    data = CL.run(raw, root / "data" / "clean")
    d = data["deals"]
    fin, plan, ps = data["finance_bookings"], data["annual_plan"], data["pipeline_snapshots"]

    # ---------------- Part A: state of the business
    bb, bb_deals = A.bookings_bridge(d, fin)
    _w(bb, pa / "bridge_bookings.csv")
    _w(bb_deals[["deal_id", "pod", "cause", "crm_val", "clean_val", "delta"]], pa / "bridge_bookings_by_deal.csv")
    pbr = A.pipeline_bridge(d, ps)
    _w(pbr, pa / "bridge_pipeline.csv")
    bpod = A.bookings_by_pod(d, fin, plan)
    _w(bpod, pa / "bookings_by_pod.csv", index=True)
    ppod = A.pipeline_by_pod(d, ps)
    _w(ppod, pa / "pipeline_by_pod.csv", index=True)
    wr = A.win_rates(d)
    _w(wr, pa / "win_rates_by_pod.csv", index=True)
    _w(A.win_rate_by(d, "channel"), pa / "win_rates_by_channel.csv", index=True)
    cyc = A.sales_cycle(d)
    _w(cyc, pa / "sales_cycle_by_pod.csv", index=True)
    col = A.collections(data["invoices"], d)
    _w(col, pa / "collections_by_pod.csv", index=True)
    _w(A.finance_cell_match(d, fin), pa / "finance_reconciliation_pod_month.csv")
    fa = A.forecast_accuracy(data["forecast_snapshots"], fin)
    _w(fa, pa / "rep_commit_accuracy.csv", index=True)

    # ---------------- Part A: forecast
    fc = F.build(d, data["stage_history"], fin)
    for k, v in fc.items():
        _w(v, pa / f"{k}.csv")

    # ---------------- Part A: diagnosis evidence
    tvh = G.target_vs_history(fin, plan, fc["forecast_summary"])
    _w(tvh, pa / "diag_target_vs_history.csv", index=True)
    cap = G.capacity_snapshot(data["reps"], data["targets"], plan, fin, data["hiring_plan"])
    _w(cap, pa / "diag_capacity.csv", index=True)
    camp, chan = G.channel_economics(d, data["campaigns"])
    _w(camp, pa / "diag_campaign_roi.csv")
    _w(chan, pa / "diag_channel_economics.csv", index=True)
    stl, stl_sum = G.speed_to_lead(data["leads"])
    _w(stl, pa / "diag_speed_to_lead.csv", index=True)
    _w(G.discount_vs_win(d), pa / "diag_discount_vs_win.csv", index=True)
    _w(G.loss_reasons(d), pa / "diag_loss_reasons.csv", index=True)
    ws, n_crq = G.crq_whitespace(data["crq"])
    _w(ws, pa / "diag_crq_whitespace.csv")
    _w(G.ownership_risk(d), pa / "diag_ownership_risk.csv")
    _w(data["dq_log"], pa / "data_quality_log.csv")

    # ---------------- Part C (also feeds Part B)
    pc = MR.run(raw, root / "outputs" / "part_c", use_llm=use_llm, data=data)

    # ---------------- Part B: motions and lists
    m2, m2f = PL.linkedin_speed_to_lead(data["leads"], d)
    rb_mean = float(fc["backtest_block_b"]["realised_over_model"].mean())
    m4, m4deals, m3_funnel = PL.enterprise_deal_desk(fc["scored_open_deals"], rb_mean)
    _w(m4deals, pb / "enterprise_deal_desk_top40.csv")
    _w(m3_funnel, pb / "funnel_m3_enterprise_desk.csv")
    _w(m2f.pop("funnel"), pb / "funnel_m2_linkedin.csv")
    _w(PL.outbound_refocus_table(d, data["campaigns"]), pb / "funnel_m4_outbound_lists.csv")
    lists, nl_val = PL.new_logo_lists(d, data["accounts"], data["leads"], data["contacts"])
    _w(lists["LinkedIn"], pb / "target_list_linkedin_new_logos.csv")
    _w(lists["Outbound Calling"], pb / "target_list_outbound_calling_new_logos.csv")
    ec = pd.read_csv(root / "outputs" / "part_c" / "target_list.csv")
    _w(ec, pb / "target_list_existing_clients.csv")
    orphan = d[d["is_open"] & ~d["is_excluded"] & (d["owner_inactive"] | d["owner_missing"])]
    sc = fc["scored_open_deals"].set_index("deal_id")
    orphan = orphan.assign(model_expected_fy27_inr=orphan["deal_id"].map(sc["expected_fy27_inr"]))
    _w(orphan[["deal_id", "deal_name", "pod", "stage", "amount_inr", "close_date", "owner_rep_id", "is_stale", "model_expected_fy27_inr"]]
       .sort_values("model_expected_fy27_inr", ascending=False), pb / "orphan_deals_to_reassign.csv")

    base = fc["forecast_summary"].groupby("scenario")["fy27_landing"].sum()
    ec_val = pc["fy27_incremental_cr"]
    motions = pd.DataFrame([
        {"motion": "M1 Existing clients: CRQ-triggered cross-sell (LinkedIn + calls by account owner)", "channel": "Existing client base",
         "owner": "Pod managers; Existing-client desk lead", "confidence": "Medium",
         "low_cr": ec_val["low"], "base_cr": ec_val["base"], "high_cr": ec_val["high"]},
        {"motion": "M2 LinkedIn: 60-minute speed-to-lead SLA + junk filter", "channel": "LinkedIn",
         "owner": "SDR team lead", "confidence": "Medium",
         **{f"{s}_cr": float(m2.loc[m2["scenario"] == s, "fy27_incremental_inr"].iloc[0]) / C.CR for s in ["low", "base", "high"]}},
        {"motion": "M3 Enterprise late-stage deal desk (top 40 Procurement / Negotiation deals)", "channel": "Outbound calling + exec sponsorship",
         "owner": "Founder + Enterprise pod manager", "confidence": "Medium-low",
         **{f"{s}_cr": float(m4.loc[m4["scenario"] == s, "fy27_incremental_inr"].iloc[0]) / C.CR for s in ["low", "base", "high"]}},
        {"motion": "M4 Outbound calling refocus: regulated BFSI / SaaS lists; halve Manufacturing and GCC-US", "channel": "Outbound calling",
         "owner": "SDR team lead", "confidence": "Low: assumed contribution", "low_cr": -0.5, "base_cr": 0.5, "high_cr": 1.5},
        {"motion": "Protect: reassign 260 orphaned open deals within 10 days", "channel": "Hygiene",
         "owner": "Pod managers", "confidence": "High (protects base)", "low_cr": 0.0, "base_cr": 0.0, "high_cr": 0.0},
    ])
    motions["note"] = ["Part C: 4-person desk, all 1,528 CRQ clients by 26 Feb, 20% wait-list holdout, 25% incrementality haircut",
                       f"{m2f['genuine_leads_per_month']:.0f} genuine leads/mo; conversion {m2f['current_conversion']:.0%} -> {m2f['sla_conversion']:.0%}; half the gap treated as causal",
                       "+2 / +5 / +8 pt win probability on the top 40 deals by value, calibrated like the forecast",
                       "ASSUMED (judgment, no dial-level history): cut cells win 10-11%, kept cells 18-20%; frees SDR hours for M1",
                       f"INR {orphan['deal_id'].map(sc['expected_fy27_inr']).sum() / C.CR:.1f} Cr of the base forecast sits on deals with no active owner"]
    _w(motions, pb / "plan_on_a_page.csv")

    # ---------------- Part A: reconciliations and sensitivities
    rec, rec_info = RC.plan_reconciliation(fc, motions, fin)
    _w(rec, pa / "reconciliation_forecast_plan_stretch.csv")
    _w(RC.sensitivity(d, data["stage_history"], fin, fc), pa / "forecast_sensitivity.csv")
    _w(RC.block_b_by_stage(fc), pa / "forecast_block_b_by_stage.csv", index=True)
    created, windows = RC.block_c_explainer(d, fc)
    _w(created, pa / "forecast_block_c_creation_history.csv")
    _w(windows, pa / "forecast_block_c_reference_windows.csv")
    prod_hist, cap_info = RC.capacity_vs_pipeline(data["targets"], data["reps"], fin, fc["forecast_summary"], data["hiring_plan"])
    _w(prod_hist, pa / "capacity_productivity_history.csv")
    ov = RC.overlap_checks(d, data["line_items"], ec, data["products"])
    _w(ov, pb / "overlap_checks_existing_client_motion.csv")
    commit_unrounded = cap_info["landing_capacity_trend_cr"] + motions["low_cr"].sum()
    commit_cr = 5 * math.floor(commit_unrounded / 5)

    head = {
        "board_target_cr": C.BOARD_TARGET_INR / C.CR,
        "booked_ytd_finance_cr": float(bb["inr"].iloc[-1] / C.CR),
        "booked_ytd_crm_report_cr": float(bb["inr"].iloc[0] / C.CR),
        "booked_ytd_clean_crm_cr": float(bb.loc[bb["step"] == "Clean CRM bookings", "inr"].iloc[0] / C.CR),
        "pipeline_crm_report_cr": float(pbr["inr"].iloc[0] / C.CR),
        "pipeline_clean_cr": float(pbr.loc[pbr["step"] == "Clean open pipeline", "inr"].iloc[0] / C.CR),
        "pipeline_live_cr": float(pbr.loc[pbr["step"] == "Live pipeline", "inr"].iloc[0] / C.CR),
        "pipeline_live_fy27_cr": float(pbr["inr"].iloc[-1] / C.CR),
        "forecast_cr": {k: round(float(v) / C.CR, 1) for k, v in base.items()},
        "motions_cr": {s: round(float(motions[f"{s}_cr"].sum()), 2) for s in ["low", "base", "high"]},
        "plan_adjusted_cr": float(rec.loc[rec["line"] == "= Plan-adjusted forecast", "inr_cr"].iloc[0]),
        "stretch": {k: (float(v) if not isinstance(v, int) else v) for k, v in rec_info.items()},
        "capacity_views": {k: float(v) for k, v in cap_info.items() if not isinstance(v, str)} | {"best_month": cap_info["best_month"]},
        "commit_cr": commit_cr, "commit_unrounded_cr": float(commit_unrounded), "stretch_cr": 350.0,
        "commit_rule": "capacity view with the 13-month productivity trend + plan motions at their low case, rounded down to the nearest 5",
        "win_rate_crm": float(wr.loc["Total", "crm_win_rate"]), "win_rate_clean": float(wr.loc["Total", "win_rate_count"]),
        "cycle_median_days": float(cyc.loc["Total", "median_days"]),
        "collection_rate_fy27": float(col.loc["Total", "collection_rate"]),
        "overdue_cr": float(col.loc["Total", "overdue"] / C.CR),
        "won_not_invoiced_cr": float(col.loc["Total", "won_not_invoiced"] / C.CR),
        "crq_clients": n_crq, "speed_to_lead": stl_sum, "linkedin_facts": m2f,
        "new_logo_list_validation": nl_val, "part_c": {k: pc[k] for k in ["fy27_incremental_cr", "clients_scored", "propensity_validation"]},
        "runtime_s": round(time.time() - t0, 1),
    }
    (pa / "headline.json").write_text(json.dumps(head, indent=2, default=float), encoding="utf-8")
    return head


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--raw", required=True)
    ap.add_argument("--root", default=".")
    ap.add_argument("--llm", action="store_true")
    a = ap.parse_args()
    h = run(a.raw, a.root, a.llm)
    print(json.dumps({k: h[k] for k in ["booked_ytd_crm_report_cr", "booked_ytd_finance_cr", "pipeline_crm_report_cr",
                                        "pipeline_live_cr", "forecast_cr", "motions_cr", "runtime_s"]}, indent=2))


if __name__ == "__main__":
    main()
