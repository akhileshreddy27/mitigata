"""Cleaned data layer: raw CRM + finance export  ->  analysis-ready tables.

Run:  python -m mitigata.clean --raw data/raw/<export>.xlsx --out data/clean

Design rules
------------
* Never edit the raw file.  Every fix is a rule in code, applied on every run.
* Never silently drop a row.  Rows are *flagged* (is_excluded / is_duplicate /
  hygiene flags) and every rule writes a line to the data-quality log with the
  number of rows and the rupee value it touched.
* Line items are the source of truth for deal value (list x (1 - discount),
  recomputed, ex-tax).  Stage history is the source of truth for dates.
* All money is converted to INR at the FX Rates tab and stored in *_inr columns.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C


# ============================================================================ helpers
class DQLog:
    """Collects one row per cleaning rule: what it did, to how many rows, and the INR touched."""

    def __init__(self) -> None:
        self.rows: list[dict] = []

    def add(self, table: str, rule: str, rows: int, inr: float = 0.0, action: str = "", note: str = "") -> None:
        self.rows.append({"table": table, "rule": rule, "rows_affected": int(rows),
                          "inr_touched_cr": round(float(inr) / C.CR, 2), "action": action, "note": note})

    def frame(self) -> pd.DataFrame:
        return pd.DataFrame(self.rows)


def _norm(s: pd.Series) -> pd.Series:
    return s.astype("string").str.strip().str.lower()


def _map_canonical(s: pd.Series, mapping: dict, default: str | None = None) -> pd.Series:
    out = _norm(s).map(mapping)
    if default is not None:
        out = out.fillna(default)
    return out


def _parse_mixed_date(v):
    """CRM close dates arrive as real dates or as dd/mm/yyyy text."""
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return pd.NaT
    if isinstance(v, str):
        return pd.to_datetime(v.strip(), format="%d/%m/%Y", errors="coerce")
    return pd.Timestamp(v)


def load_raw(path: str | Path) -> dict[str, pd.DataFrame]:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Input workbook not found: {path}")
    raw = pd.read_excel(path, sheet_name=None)
    validate_schema(raw)
    return raw

def classify_amounts(amount: pd.Series, li_value: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Compare the typed deal amount with the line-item truth and name the entry error.
    Returns (fix label, clean value in deal currency).  Pure function: unit-tested."""
    r = amount / li_value
    has_li = li_value.notna() & (li_value > 0)
    fix = pd.Series("ok", index=amount.index, dtype="object")
    fix[amount.isna()] = "amount_blank"
    cond = has_li & amount.notna()
    fix[cond & ((r - 1).abs() > C.AMOUNT_TOLERANCE)] = "mismatch_other"
    fix[cond & ((r - (1 + C.GST_RATE)).abs() < 0.005)] = "gst_included"
    fix[cond & ((r * C.LAKH - 1).abs() < 0.01)] = "entered_in_lakhs"
    fix[cond & ((r / 100 - 1).abs() < 0.01)] = "extra_two_zeros"
    fix[cond & amount.isin(C.PLACEHOLDER_AMOUNTS) & ((r - 1).abs() > C.AMOUNT_TOLERANCE)] = "placeholder"
    fix[~has_li & amount.notna()] = "no_line_items"
    fix[~has_li & amount.isin(C.PLACEHOLDER_AMOUNTS)] = "placeholder_no_lines"
    fix[~has_li & amount.isna()] = "no_value"
    clean = pd.Series(np.where(has_li, li_value, amount), index=amount.index, dtype="float64")
    clean[fix.isin(["placeholder_no_lines", "no_value"])] = np.nan
    return fix, clean


# ============================================================================ schema
REQUIRED_COLUMNS = {
    "Accounts": ["account_id", "account_name", "industry", "segment", "employee_band", "country", "city", "created_date", "domain"],
    "Deals": ["deal_id", "account_id", "owner_rep_id", "pod", "deal_type", "lead_source", "campaign_id", "primary_sku_code", "pillar",
              "create_date", "stage", "stage_entered_date", "stage_probability", "forecast_category", "close_date",
              "close_date_push_count", "currency", "amount", "discount_pct", "lost_reason", "competitor"],
    "Line Items": ["deal_id", "sku_code", "list_amount", "discount_pct", "net_amount", "currency"],
    "Stage History": ["deal_id", "stage", "entered_date", "exited_date"],
    "Activities": ["deal_id", "activity_date", "outcome"],
    "Invoices": ["invoice_id", "deal_id", "invoice_date", "due_date", "currency", "amount_ex_tax", "status", "paid_date"],
    "Targets": ["rep_id", "pod", "month", "quota_inr", "ramp_pct"],
    "Leads": ["lead_id", "created_at", "company_name_raw", "job_title_raw", "email", "country_raw", "message",
              "assigned_sdr_id", "first_response_minutes", "lead_status", "converted_deal_id"],
    "CRQ Questionnaire": ["account_id", "submitted_date", "annual_revenue_inr_cr", "last_vapt_date", "cyber_insurance_in_place",
                          "cyber_sum_insured_inr_cr", "estimated_annual_loss_inr_cr", "regulators", "policy_renewal_month"],
    "Contacts": ["contact_id", "account_id", "first_name", "last_name", "job_title"],
    "Call Notes": ["note_id", "deal_id", "note_date", "note_text"],
    "Reps": ["rep_id", "rep_name", "role", "pod", "status", "exit_date"],
    "Products": ["sku_code", "product_name", "pillar"], "Campaigns": ["campaign_id", "campaign_name", "campaign_type", "spend_inr"],
    "Annual Plan": ["fiscal_year", "quarter", "pod", "bookings_target_inr", "planned_ae_headcount"],
    "Finance Bookings": ["month", "fiscal_year", "pod", "motion", "booked_deals", "bookings_inr"],
    "Pipeline Snapshots": ["snapshot_date", "pod", "stage", "open_deals", "open_value_inr"],
    "Forecast Snapshots": ["snapshot_date", "rep_id", "pod", "commit_inr", "best_case_inr"],
    "Hiring Plan": ["req_id", "pod", "status", "planned_start_month"], "FX Rates": ["currency", "inr_per_unit"],
    "Deal Contacts": ["deal_id", "contact_id"], "Fiscal Calendar": ["month"],
}


class SchemaError(ValueError):
    pass


def validate_schema(raw: dict[str, pd.DataFrame]) -> None:
    problems = []
    for sheet, cols in REQUIRED_COLUMNS.items():
        if sheet not in raw:
            problems.append(f"missing tab '{sheet}'")
            continue
        miss = [c for c in cols if c not in raw[sheet].columns]
        if miss:
            problems.append(f"tab '{sheet}' is missing columns {miss}")
        if raw[sheet].empty:
            problems.append(f"tab '{sheet}' is empty")
    if not problems:
        fx = set(raw["FX Rates"]["currency"])
        for sheet in ["Deals", "Line Items", "Invoices"]:
            unknown = set(raw[sheet]["currency"].dropna()) - fx
            if unknown:
                problems.append(f"tab '{sheet}' uses currencies with no FX rate: {sorted(unknown)}")
    if problems:
        raise SchemaError("Input workbook failed validation:" + "".join(chr(10) + "  - " + p for p in problems))



# ============================================================================ accounts
def clean_accounts(raw, log: DQLog):
    a = raw["Accounts"].copy()
    a["account_name"] = a["account_name"].astype("string").str.strip().str.replace(r"\s+", " ", regex=True)

    is_test = a["account_name"].str.contains(C.TEST_ACCOUNT_PATTERN, case=False, regex=True, na=False)
    a["is_test"] = is_test
    log.add("Accounts", "Test / dummy accounts flagged", is_test.sum(), action="exclude from all metrics",
            note=", ".join(a.loc[is_test, "account_name"]))

    # Duplicate accounts share an email domain.  Master = earliest created record.
    a = a.sort_values(["domain", "created_date", "account_id"])
    a["master_account_id"] = a.groupby("domain")["account_id"].transform("first")
    a["is_duplicate_account"] = a["account_id"] != a["master_account_id"]
    log.add("Accounts", "Duplicate accounts (same domain) merged to earliest record",
            a["is_duplicate_account"].sum(), action="re-point deals, contacts, CRQ to master")

    before = a["country"].copy()
    a["country"] = _map_canonical(a["country"], C.COUNTRY_MAP).fillna(a["country"])
    log.add("Accounts", "Country spellings normalised (IN/IND/Bharat/india -> India, etc.)",
            (before != a["country"]).sum(), action="normalise")

    before = a["industry"].copy()
    a["industry"] = _map_canonical(a["industry"], C.INDUSTRY_MAP)
    log.add("Accounts", "Industry synonyms/case normalised; blanks set to Unknown",
            ((before != a["industry"]) | before.isna()).sum(), action="normalise")
    a["industry"] = a["industry"].fillna("Unknown")

    before = a["city"].copy()
    a["city"] = _map_canonical(a["city"], C.CITY_MAP).fillna(a["city"].astype("string").str.strip().str.title())
    log.add("Accounts", "City aliases normalised (Madras, BLR, Bombay, Gurgaon ...)",
            (before.astype("string") != a["city"]).fillna(True).sum(), action="normalise")

    miss = a["segment"].isna()
    a["segment_inferred"] = miss & a["employee_band"].notna()
    a.loc[miss, "segment"] = a.loc[miss, "employee_band"].map(C.EMPLOYEE_BAND_TO_SEGMENT)
    log.add("Accounts", "Missing segment inferred from employee band", a["segment_inferred"].sum(),
            action="infer", note=f"{int(a['segment'].isna().sum())} still unknown")
    a["segment"] = a["segment"].fillna("Unknown")
    a["region"] = np.where(a["country"] == "India", "India", "International")

    account_map = dict(zip(a["account_id"], a["master_account_id"]))
    return a.sort_values("account_id").reset_index(drop=True), account_map


# ============================================================================ line items
def clean_line_items(raw, fx: dict, log: DQLog):
    li = raw["Line Items"].copy()
    li["net_recomputed"] = (li["list_amount"] * (1 - li["discount_pct"] / 100)).round(2)
    bad = (li["net_recomputed"] - li["net_amount"]).abs() > 1
    log.add("Line Items", "net_amount inconsistent with list x (1 - discount); recomputed", bad.sum(),
            inr=((li.loc[bad, "net_amount"] - li.loc[bad, "net_recomputed"]) * li.loc[bad, "currency"].map(fx)).abs().sum(),
            action="use list x (1 - discount)")
    li["net_inr"] = li["net_recomputed"] * li["currency"].map(fx)
    return li


# ============================================================================ deals
def clean_deals(raw, accounts, account_map, li, fx: dict, log: DQLog):
    d = raw["Deals"].copy()
    reps = raw["Reps"].set_index("rep_id")
    sh = raw["Stage History"]

    # ---- dates
    is_text = d["close_date"].map(lambda v: isinstance(v, str))
    d["close_date"] = d["close_date"].map(_parse_mixed_date)
    log.add("Deals", "close_date stored as dd/mm/yyyy text; parsed", is_text.sum(), action="parse")
    log.add("Deals", "close_date blank", d["close_date"].isna().sum(), action="use stage history / flag")

    # ---- account re-pointing and test exclusion
    d["account_id_raw"] = d["account_id"]
    d["account_id"] = d["account_id"].map(account_map).fillna(d["account_id"])
    log.add("Deals", "Deals re-pointed from duplicate account to master", (d["account_id"] != d["account_id_raw"]).sum(),
            action="re-point")
    test_ids = set(accounts.loc[accounts["is_test"], "account_id"])
    d["is_excluded"] = d["account_id"].isin(test_ids)
    d["exclusion_reason"] = np.where(d["is_excluded"], "test account", "")

    # ---- value: line items are the truth
    agg = li.groupby("deal_id").agg(li_value=("net_recomputed", "sum"), li_count=("sku_code", "size"))
    d = d.merge(agg, left_on="deal_id", right_index=True, how="left")
    d["fx"] = d["currency"].map(fx)
    d["amount_crm_inr"] = d["amount"] * d["fx"]           # what the CRM shows (it converts FX correctly)
    d["amount_fix"], d["amount_clean"] = classify_amounts(d["amount"], d["li_value"])
    d["amount_inr"] = d["amount_clean"] * d["fx"]
    d["amount_verified"] = d["li_value"].notna() & (d["li_value"] > 0)
    for k, desc in [("gst_included", "Deal amount includes 18% GST (amount = 1.18 x line items)"),
                    ("entered_in_lakhs", "Deal amount typed in lakhs (e.g. 3.85 for 3,85,000)"),
                    ("extra_two_zeros", "Deal amount has two extra zeros (100x line items)"),
                    ("placeholder", "Placeholder amount (1 / 100 / 1,000 / 1L / 10L) on a deal with line items"),
                    ("mismatch_other", "Deal amount disagrees with line items for no known reason"),
                    ("amount_blank", "Deal amount blank; value taken from line items"),
                    ("placeholder_no_lines", "Placeholder amount and no line items: value unknown"),
                    ("no_line_items", "No line items: CRM amount kept, marked unverified"),
                    ("no_value", "No amount and no line items: value unknown")]:
        m = d["amount_fix"] == k
        log.add("Deals", desc, m.sum(), inr=(d.loc[m, "amount_crm_inr"].fillna(0) - d.loc[m, "amount_inr"].fillna(0)).abs().sum(),
                action="use line items" if k not in ("no_line_items", "placeholder_no_lines", "no_value") else "flag")

    # ---- stage history: dates of record
    shc = sh.drop_duplicates(["deal_id", "stage", "entered_date"])
    won_dt = shc[shc["stage"] == "Closed Won"].groupby("deal_id")["entered_date"].min()
    exit_dt = shc[shc["stage"].isin(C.EXIT_STAGES)].groupby("deal_id")["entered_date"].min()
    hist_n = shc.groupby("deal_id").size()
    po_dt = shc[shc["stage"] == "Signed PO Received"].groupby("deal_id")["entered_date"].min()
    d["won_date"] = d["deal_id"].map(won_dt)
    d["exit_date"] = d["deal_id"].map(exit_dt)
    d["po_date"] = d["deal_id"].map(po_dt)
    d["history_rows"] = d["deal_id"].map(hist_n).fillna(0).astype(int)
    d["is_won"] = d["stage"].eq("Closed Won")
    d["is_lost"] = d["stage"].isin(C.EXIT_STAGES)
    d["is_open"] = d["stage"].isin(C.OPEN_STAGES)
    won_mismatch = d["is_won"] & d["won_date"].notna() & (d["won_date"] != d["close_date"])
    log.add("Deals", "Won deals whose close_date disagrees with the Closed Won stage-history date", won_mismatch.sum(),
            inr=d.loc[won_mismatch, "amount_inr"].sum(), action="book on stage-history date")
    d["booking_date"] = d["won_date"].where(d["won_date"].notna(), d["close_date"]).where(d["is_won"])
    d["booking_month"] = d["booking_date"].dt.to_period("M").dt.to_timestamp()
    d["closed_date"] = np.where(d["is_won"], d["booking_date"], d["exit_date"].fillna(d["close_date"]))
    d["closed_date"] = pd.to_datetime(d["closed_date"])
    cbc = d["close_date"] < d["create_date"]
    log.add("Deals", "close_date earlier than create_date", cbc.sum(), action="flag; stage history used for won deals")
    skipped = d["is_won"] & (d["history_rows"] <= 2)
    d["won_without_history"] = skipped
    log.add("Deals", "Won deals with no stage path (jumped straight to Closed Won)", skipped.sum(),
            inr=d.loc[skipped, "amount_inr"].sum(), action="keep (finance booked them) but flag for audit")

    # ---- duplicates: same master account + SKU + value, created within the window
    d = d.sort_values(["account_id", "primary_sku_code", "create_date", "deal_id"]).reset_index(drop=True)
    d["val_key"] = d["amount_clean"].round(-2).fillna(-1)
    d["stage_rank"] = d["stage"].map(C.STAGE_RANK)
    d["is_duplicate"] = False
    d["duplicate_of"] = ""
    grp = d[~d["is_excluded"]].groupby(["account_id", "primary_sku_code", "val_key"])
    for _, g in grp:
        if len(g) < 2:
            continue
        g = g.sort_values("create_date")
        clusters, cur = [], [g.index[0]]
        for i in g.index[1:]:
            if (d.at[i, "create_date"] - d.at[cur[-1], "create_date"]).days <= C.DUPLICATE_WINDOW_DAYS:
                cur.append(i)
            else:
                clusters.append(cur); cur = [i]
        clusters.append(cur)
        for cl in clusters:
            if len(cl) < 2:
                continue
            sub = d.loc[cl].sort_values(["stage_rank", "create_date"], ascending=[False, True])
            keep = sub.index[0]
            for i in sub.index[1:]:
                d.at[i, "is_duplicate"] = True
                d.at[i, "duplicate_of"] = d.at[keep, "deal_id"]
    dup = d["is_duplicate"]
    log.add("Deals", "Duplicate opportunities (same account + SKU + value within 30 days); furthest-stage record kept",
            dup.sum(), inr=d.loc[dup, "amount_inr"].sum(), action="exclude duplicate copy",
            note=f"{int((dup & d['is_open']).sum())} open, {int((dup & d['is_won']).sum())} won")
    d.loc[dup, "is_excluded"] = True
    d.loc[dup, "exclusion_reason"] = "duplicate"

    # ---- deal type
    prior_won = d[d["is_won"]].groupby("account_id")["booking_date"].min()
    miss = d["deal_type"].isna()
    first_win = d["account_id"].map(prior_won)
    d["deal_type_inferred"] = miss
    d.loc[miss, "deal_type"] = np.where(first_win[miss] < d.loc[miss, "create_date"], "Upsell / Cross-sell", "New Business")
    log.add("Deals", "deal_type blank; inferred (account already a client -> Upsell / Cross-sell)", miss.sum(), action="infer")
    d["motion"] = np.where(d["deal_type"].isin(["Renewal", "Upsell / Cross-sell"]), "Renewal and expansion", "New business")

    # ---- channel
    camp = raw["Campaigns"].set_index("campaign_id")["campaign_type"].map(C.CAMPAIGN_TYPE_TO_CHANNEL)
    ch = _map_canonical(d["lead_source"], C.LEAD_SOURCE_MAP)
    raw_n = d["lead_source"].astype("string").str.strip().nunique()
    filled = ch.isna() & d["campaign_id"].map(camp).notna()
    ch = ch.fillna(d["campaign_id"].map(camp)).fillna("Unknown")
    d["channel"] = ch
    log.add("Deals", f"lead_source: {raw_n} free-text values collapsed to 7 channels", d["lead_source"].notna().sum(), action="normalise")
    log.add("Deals", "lead_source blank; channel back-filled from campaign", filled.sum(), action="infer")

    d["lost_reason_clean"] = _map_canonical(d["lost_reason"], C.LOST_REASON_MAP)
    log.add("Deals", "lost_reason free text collapsed to 9 reasons", d["lost_reason"].notna().sum(), action="normalise")

    # ---- ownership and pod credit (finance credits the owner's pod; validated in reconcile.py)
    d["owner_pod"] = d["owner_rep_id"].map(reps["pod"])
    d["owner_role"] = d["owner_rep_id"].map(reps["role"])
    d["owner_status"] = d["owner_rep_id"].map(reps["status"])
    d["pod_crm"] = d["pod"]
    use_owner = d["owner_pod"].isin(C.SELLING_PODS)
    d["pod"] = np.where(use_owner, d["owner_pod"], d["pod_crm"])
    mm = d["pod"] != d["pod_crm"]
    log.add("Deals", "Deal pod differs from owner's pod; credited to owner's pod (matches finance ledger)", mm.sum(),
            inr=d.loc[mm & d["is_won"], "amount_inr"].sum(), action="re-credit")
    d["owner_missing"] = d["owner_rep_id"].isna()
    d["owner_inactive"] = d["owner_status"].eq("Inactive")
    d["owner_not_ae"] = d["owner_role"].isin(["SDR", "Pod Manager"])
    log.add("Deals", "Deals with no owner", d["owner_missing"].sum(), action="flag; route to pod manager")
    log.add("Deals", "Open deals owned by reps who have left", (d["owner_inactive"] & d["is_open"]).sum(),
            inr=d.loc[d["owner_inactive"] & d["is_open"], "amount_inr"].sum(), action="flag; reassign")
    log.add("Deals", "Deals owned by an SDR or pod manager rather than an AE", d["owner_not_ae"].sum(), action="flag")

    # ---- stage / probability / forecast category consistency
    d["crm_default_prob"] = d["stage"].map(C.CRM_STAGE_PROBABILITY)
    po = (d["stage_probability"] - d["crm_default_prob"]).abs() > 1e-9
    log.add("Deals", "stage_probability overridden away from the stage default", po.sum(), action="ignore; use stage default")
    fc_blank = d["is_open"] & d["forecast_category"].isna()
    fc_early_commit = d["is_open"] & d["forecast_category"].eq("Commit") & (d["stage_rank"] <= C.STAGE_RANK["Questionnaire"])
    log.add("Deals", "Open deals with blank forecast category", fc_blank.sum(), action="flag")
    log.add("Deals", "Commit called on a deal still at Questionnaire or earlier", fc_early_commit.sum(),
            inr=d.loc[fc_early_commit, "amount_inr"].sum(), action="flag")
    d["fc_inconsistent"] = fc_blank | fc_early_commit

    d = d.drop(columns=["val_key"]).sort_values("deal_id").reset_index(drop=True)
    return d


def add_hygiene_flags(d: pd.DataFrame, acts: pd.DataFrame, shc: pd.DataFrame, log: DQLog) -> pd.DataFrame:
    """Flags that decide whether an open deal is real, live pipeline."""
    last_act = acts.groupby("deal_id")["activity_date"].max()
    d["activity_count"] = d["deal_id"].map(acts.groupby("deal_id").size()).fillna(0).astype(int)

    # Shell records: no stage history, no activity, no line items.  They never went
    # through the pipeline (the CRM's own pipeline report already leaves them out).
    shell = (d["history_rows"] == 0) & (d["activity_count"] == 0) & ~d["amount_verified"]
    d["is_shell"] = shell
    log.add("Deals", "Shell records (no stage history, no activity, no line items)", shell.sum(),
            inr=d.loc[shell, "amount_crm_inr"].sum(), action="exclude",
            note=f"{int((shell & d['is_won']).sum())} marked Closed Won")
    newly = shell & ~d["is_excluded"]
    d.loc[newly, "is_excluded"] = True
    d.loc[newly, "exclusion_reason"] = "shell record"
    d["last_activity"] = d["deal_id"].map(last_act)
    d["days_since_activity"] = (C.SNAPSHOT_DATE - d["last_activity"]).dt.days
    d["stage_age_days"] = (C.SNAPSHOT_DATE - d["stage_entered_date"]).dt.days

    # time-in-stage benchmark: p90 of how long deals that eventually WON spent in each stage
    won_ids = set(d.loc[d["is_won"], "deal_id"])
    t = shc[shc["deal_id"].isin(won_ids) & shc["exited_date"].notna()].copy()
    t["days"] = (t["exited_date"] - t["entered_date"]).dt.days
    p90 = t.groupby("stage")["days"].quantile(0.9)
    d["stage_age_p90_won"] = d["stage"].map(p90)

    o = d["is_open"] & ~d["is_excluded"]
    d["flag_close_date_past"] = o & (d["close_date"] < C.SNAPSHOT_DATE)
    d["flag_no_recent_activity"] = o & (d["days_since_activity"].isna() | (d["days_since_activity"] > C.STALE_NO_ACTIVITY_DAYS))
    d["flag_stuck_in_stage"] = o & (d["stage_age_days"] > d["stage_age_p90_won"])
    d["flag_pushed"] = o & (d["close_date_push_count"] >= C.MAX_PUSHES_HEALTHY)
    d["flag_value_unknown"] = o & d["amount_inr"].isna()
    flags = ["flag_close_date_past", "flag_no_recent_activity", "flag_stuck_in_stage", "flag_pushed"]
    d["hygiene_flag_count"] = d[flags].sum(axis=1)
    # Stale = at least two of: close date already past / no activity in 45 days /
    # in stage longer than 90% of eventual winners needed.
    core = d[["flag_close_date_past", "flag_no_recent_activity", "flag_stuck_in_stage"]].sum(axis=1)
    d["is_stale"] = o & (core >= 2)
    d["is_live_pipeline"] = o & ~d["is_stale"] & d["amount_inr"].notna()
    for f, txt in [("flag_close_date_past", "Open deals with an expected close date already in the past"),
                   ("flag_no_recent_activity", f"Open deals with no activity in {C.STALE_NO_ACTIVITY_DAYS} days"),
                   ("flag_stuck_in_stage", "Open deals in their stage longer than 90% of eventual winners"),
                   ("flag_pushed", f"Open deals whose close date was pushed {C.MAX_PUSHES_HEALTHY}+ times"),
                   ("is_stale", "STALE: 2+ of (close date past, no activity 45d, stuck beyond p90 of winners)")]:
        log.add("Deals", txt, d[f].sum(), inr=d.loc[d[f], "amount_inr"].sum(), action="exclude from live pipeline" if f == "is_stale" else "flag")
    return d


# ============================================================================ other tables
def clean_stage_history(raw, log):
    sh = raw["Stage History"]
    out = sh.drop_duplicates(["deal_id", "stage", "entered_date"]).copy()
    log.add("Stage History", "Duplicate stage-entry rows removed", len(sh) - len(out), action="drop")
    out["days_in_stage"] = (out["exited_date"].fillna(C.SNAPSHOT_DATE) - out["entered_date"]).dt.days
    return out


def clean_activities(raw, log):
    a = raw["Activities"].copy()
    fut = a["activity_date"] > C.SNAPSHOT_DATE
    log.add("Activities", "Activities dated after the snapshot (future-dated)", fut.sum(), action="exclude")
    a = a[~fut].copy()
    log.add("Activities", "Activities with no outcome recorded", a["outcome"].isna().sum(), action="flag")
    return a


def clean_invoices(raw, fx, log):
    inv = raw["Invoices"].copy()
    n0 = len(inv)
    inv = inv.drop_duplicates()
    inv = inv.drop_duplicates("invoice_id", keep="first")
    log.add("Invoices", "Duplicate invoice rows removed", n0 - len(inv),
            inr=raw["Invoices"].loc[raw["Invoices"].duplicated("invoice_id"), "amount_ex_tax"].sum(), action="drop")
    cn = inv["status"].eq("Credit Note")
    log.add("Invoices", "Credit notes (negative invoices) kept as reversals", cn.sum(),
            inr=(inv.loc[cn, "amount_ex_tax"] * inv.loc[cn, "currency"].map(fx)).abs().sum(), action="net off")
    inv["amount_inr"] = inv["amount_ex_tax"] * inv["currency"].map(fx)
    inv["is_overdue_at_snapshot"] = inv["status"].isin(["Open", "Overdue"]) & (inv["due_date"] < C.SNAPSHOT_DATE)
    inv["days_to_pay"] = (inv["paid_date"] - inv["invoice_date"]).dt.days
    return inv


def clean_targets(raw, log):
    t = raw["Targets"].copy()
    t["_row"] = range(len(t))
    dup = t.duplicated(["rep_id", "month"], keep="last")
    log.add("Targets", "Conflicting duplicate quota rows for the same rep-month; last-entered row kept",
            dup.sum(), inr=t.loc[dup, "quota_inr"].sum(), action="drop earlier row")
    t = t[~dup].drop(columns="_row")
    t["effective_quota_inr"] = t["quota_inr"] * t["ramp_pct"]
    return t


def clean_leads(raw, log):
    l = raw["Leads"].copy()
    fut = l["created_at"] > C.SNAPSHOT_DATE + pd.Timedelta(days=1)
    log.add("Leads", "Leads created after the snapshot", fut.sum(), action="exclude")
    l = l[~fut].copy()
    l["company_name"] = l["company_name_raw"].astype("string").str.strip().str.title()
    l["country"] = _map_canonical(l["country_raw"], C.COUNTRY_MAP).fillna(l["country_raw"])
    neg = l["first_response_minutes"] < 0
    log.add("Leads", "Negative first-response time (touch logged before the form fill)", neg.sum(), action="set blank")
    l.loc[neg, "first_response_minutes"] = np.nan
    title = l["job_title_raw"].astype("string").str.lower().str.strip()
    msg = l["message"].astype("string").str.lower()
    dom = l["email"].astype("string").str.split("@").str[-1].str.lower()
    pat = "|".join(C.JUNK_MESSAGE_PATTERNS)
    l["is_free_email"] = dom.isin(C.FREE_EMAIL_DOMAINS)
    l["is_junk"] = title.isin(C.JUNK_TITLES) | msg.str.contains(pat, regex=True, na=False) | l["country"].isin(["Nigeria", "Bangladesh"])
    log.add("Leads", "Junk form fills (students, job seekers, vendors pitching, out-of-market countries)", l["is_junk"].sum(), action="flag; do not route to SDR")
    log.add("Leads", "Leads never assigned to an SDR", l["assigned_sdr_id"].isna().sum(), action="flag")
    return l


def _parse_revenue(v):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return np.nan
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).lower().replace(",", "")
    m = re.search(r"(\d+(?:\.\d+)?)", s)
    if not m:
        return np.nan
    val = float(m.group(1))
    if "lakh" in s:
        val = val / 100
    return val


def clean_crq(raw, account_map, log):
    q = raw["CRQ Questionnaire"].copy()
    txt = q["annual_revenue_inr_cr"].map(lambda v: isinstance(v, str))
    q["annual_revenue_inr_cr"] = q["annual_revenue_inr_cr"].map(_parse_revenue)
    log.add("CRQ Questionnaire", "Revenue typed as text ('INR 72 crore', '~345'); parsed to number", txt.sum(), action="parse")
    q["account_id_raw"] = q["account_id"]
    q["account_id"] = q["account_id"].map(account_map).fillna(q["account_id"])
    fut = q["last_vapt_date"] > C.SNAPSHOT_DATE
    log.add("CRQ Questionnaire", "last_vapt_date in the future (planned, not done)", fut.sum(), action="treat as not done")
    q.loc[fut, "last_vapt_date"] = pd.NaT
    q = q.sort_values(["account_id", "submitted_date"])
    multi = q.duplicated("account_id", keep="last")
    log.add("CRQ Questionnaire", "Older CRQ responses superseded by a newer one for the same client", multi.sum(), action="keep latest")
    q["is_latest"] = ~multi
    return q


def clean_contacts(raw, account_map, log):
    c = raw["Contacts"].copy()
    c["account_id"] = c["account_id"].map(account_map).fillna(c["account_id"])
    log.add("Contacts", "Contacts with no job title / seniority", c["job_title"].isna().sum(), action="flag")
    return c


def clean_call_notes(raw, log):
    n = raw["Call Notes"].copy()
    n["note_text"] = n["note_text"].astype("string").str.strip()
    fut = n["note_date"] > C.SNAPSHOT_DATE
    log.add("Call Notes", "Notes dated after the snapshot", fut.sum(), action="exclude")
    n = n[~fut].copy()
    n["is_low_information"] = n["note_text"].isna() | (n["note_text"].str.len() < 30)
    log.add("Call Notes", "Low-information notes ('RNR x3', 'good call', '-')", n["is_low_information"].sum(), action="flag")
    return n


# ============================================================================ orchestration
def run(raw_path: str | Path, out_dir: str | Path | None = None) -> dict[str, pd.DataFrame]:
    raw = load_raw(raw_path)
    log = DQLog()
    fx = dict(zip(raw["FX Rates"]["currency"], raw["FX Rates"]["inr_per_unit"]))

    accounts, account_map = clean_accounts(raw, log)
    li = clean_line_items(raw, fx, log)
    deals = clean_deals(raw, accounts, account_map, li, fx, log)
    shc = clean_stage_history(raw, log)
    acts = clean_activities(raw, log)
    deals = add_hygiene_flags(deals, acts, shc, log)
    out = {
        "accounts": accounts, "deals": deals, "line_items": li, "stage_history": shc, "activities": acts,
        "invoices": clean_invoices(raw, fx, log), "targets": clean_targets(raw, log), "leads": clean_leads(raw, log),
        "crq": clean_crq(raw, account_map, log), "contacts": clean_contacts(raw, account_map, log),
        "call_notes": clean_call_notes(raw, log),
        # reference tables pass through unchanged
        "reps": raw["Reps"], "products": raw["Products"], "campaigns": raw["Campaigns"],
        "annual_plan": raw["Annual Plan"], "finance_bookings": raw["Finance Bookings"],
        "pipeline_snapshots": raw["Pipeline Snapshots"], "forecast_snapshots": raw["Forecast Snapshots"],
        "hiring_plan": raw["Hiring Plan"], "fiscal_calendar": raw["Fiscal Calendar"], "fx_rates": raw["FX Rates"],
        "deal_contacts": raw["Deal Contacts"],
    }
    out["dq_log"] = log.frame()
    if out_dir:
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        for k, v in out.items():
            v.to_csv(out_dir / f"{k}.csv", index=False)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--raw", required=True)
    ap.add_argument("--out", default="data/clean")
    a = ap.parse_args()
    out = run(a.raw, a.out)
    print(out["dq_log"].to_string(index=False))


if __name__ == "__main__":
    main()
