"""Smoke tests on the generated outputs.  Run after build_all:  python -m pytest -q"""
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
A, B, C = ROOT / "outputs" / "part_a", ROOT / "outputs" / "part_b", ROOT / "outputs" / "part_c"


def test_bookings_bridge_sums_exactly():
    b = pd.read_csv(A / "bridge_bookings.csv")
    deltas = b.loc[b["kind"] == "delta", "inr"].sum()
    assert abs(b["inr"].iloc[0] + deltas - b["inr"].iloc[-1]) < 1


def test_clean_crm_reconciles_to_ledger_within_half_percent():
    b = pd.read_csv(A / "bridge_bookings.csv").set_index("step")
    clean = b.at["Clean CRM bookings", "inr"]
    ledger = b["inr"].iloc[-1]
    assert abs(clean - ledger) / ledger < 0.005


def test_pipeline_bridge_sums_exactly():
    b = pd.read_csv(A / "bridge_pipeline.csv")
    run = b["inr"].iloc[0]
    for r in b.iloc[1:].itertuples():
        if r.kind == "delta":
            run += r.inr
        else:
            assert abs(run - r.inr) < 1, r.step
            run = r.inr


def test_forecast_ordering_and_blocks():
    f = pd.read_csv(A / "forecast_summary.csv")
    t = f.groupby("scenario")["fy27_landing"].sum()
    assert t["low"] < t["base"] < t["high"]
    m = pd.read_csv(A / "forecast_monthly.csv")
    base = f[f.scenario == "base"]
    assert abs(m[m.scenario == "base"]["total"].sum() - (base["open_pipeline_nov_mar"] + base["new_pipeline_nov_mar"]).sum()) < 1


def test_part_c_list_and_assets():
    t = pd.read_csv(C / "target_list.csv")
    assert len(t) >= 50 and t["rank"].is_monotonic_increasing
    assert t[["lead_sku", "trigger_signal", "owner_name"]].notna().all().all()
    a = pd.read_csv(C / "outreach_assets.csv")
    assert len(a) == 20
    assert (a["linkedin_1_connection_note"].str.len() <= 300).all()
    assert a["validation_issues"].isna().all()
    for col in ["call_script", "linkedin_1_connection_note", "linkedin_2_day3", "linkedin_3_day8"]:
        assert not a[col].str.contains("email", case=False).any()


def test_plan_lists_exist():
    for f in ["target_list_existing_clients.csv", "target_list_linkedin_new_logos.csv", "target_list_outbound_calling_new_logos.csv", "plan_on_a_page.csv"]:
        assert len(pd.read_csv(B / f)) > 0


def test_headline_consistency():
    h = json.loads((A / "headline.json").read_text())
    assert h["pipeline_live_cr"] < h["pipeline_clean_cr"] < h["pipeline_crm_report_cr"] + 50
    assert h["win_rate_clean"] < h["win_rate_crm"]
