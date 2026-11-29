"""Unit tests on the critical transformations, using small synthetic inputs (no dataset needed)."""
import numpy as np
import pandas as pd

from mitigata import clean as CL, config as C
from mitigata.motion import economics as E, outreach as O, plays as P


def test_amount_rules_name_each_entry_error():
    amt = pd.Series([118000.0, 1.5, 15000000.0, 100.0, np.nan, 120000.0, 1.0, 250000.0])
    li = pd.Series([100000.0, 150000.0, 150000.0, 2600000.0, 300000.0, np.nan, np.nan, 250000.0])
    fix, val = CL.classify_amounts(amt, li)
    assert list(fix) == ["gst_included", "entered_in_lakhs", "extra_two_zeros", "placeholder", "amount_blank",
                         "no_line_items", "placeholder_no_lines", "ok"]
    assert val[0] == 100000 and val[1] == 150000 and val[5] == 120000 and np.isnan(val[6])


def test_text_dates_are_day_first():
    assert CL._parse_mixed_date("07/01/2027") == pd.Timestamp("2027-01-07")
    assert pd.isna(CL._parse_mixed_date(None))


def test_lead_source_and_country_mapping():
    s = pd.Series(["OB", " linkedin ", "Ref", "CRQ", "Bharat", None])
    m = CL._map_canonical(s, {**C.LEAD_SOURCE_MAP, **C.COUNTRY_MAP})
    assert list(m[:5]) == ["Outbound Calling", "LinkedIn", "Referral", "Existing Client", "India"]


def test_schema_validation_reports_missing_columns():
    raw = {k: pd.DataFrame({c: [1] for c in v}) for k, v in CL.REQUIRED_COLUMNS.items()}
    for k in ["Deals", "Line Items", "Invoices", "FX Rates"]:
        raw[k]["currency"] = "INR"
    CL.validate_schema(raw)  # complete -> no error
    raw["Deals"] = raw["Deals"].drop(columns=["amount"])
    try:
        CL.validate_schema(raw)
        raise AssertionError("expected SchemaError")
    except CL.SchemaError as e:
        assert "amount" in str(e)


def test_crq_triggers():
    r = pd.Series({"cyber_insurance_in_place": "Yes", "cyber_sum_insured_inr_cr": 5.0, "estimated_annual_loss_inr_cr": 9.0,
                   "regulators": "RBI; SEBI", "mfa_coverage_pct": 80, "edr_coverage_pct": 50, "critical_vendors": 40,
                   "policy_renewal_month": "Jan", "ir_retainer_in_place": "No", "last_vapt_date": pd.NaT,
                   "soc_monitoring": None, "certifications_held": None})
    t = P.active_triggers(r, pd.Timestamp("2026-10-31"))
    assert set(t) == {"underinsured", "regulator", "identity_endpoint", "policy_renewal"}
    assert P.regulator_lead_sku(r) == "rbi_cyber"
    assert set(P.absence_gaps(r, pd.Timestamp("2026-10-31"))) == {"no_ir", "vapt_stale", "no_soc", "no_cert"}


def test_outreach_validators():
    a = {k: "Hi there" for k in O.TEXT_FIELDS}
    assert O.validate_asset(a) == []
    a["linkedin_1_connection_note"] = "x" * 301
    a["linkedin_2_day3"] = "Please check your email"
    issues = O.validate_asset(a)
    assert any("300" in i for i in issues) and any("email" in i for i in issues)
    orig = {k: "INR 5 lakh in 20 minutes" for k in O.TEXT_FIELDS}
    new = dict(orig, call_script="INR 7 lakh in 20 minutes")
    assert any("7" in i for i in O.validate_rewrite(orig, new))


def test_workload_arithmetic():
    assert abs(E.hours_per_account() - sum(E.DESK_TASKS.values()) / 60) < 1e-9
    assert abs(E.productive_hours_per_fte_week() - 40 * 0.85 * 0.75) < 1e-9
    assert E.required_fte(900) < E.required_fte(1800)
