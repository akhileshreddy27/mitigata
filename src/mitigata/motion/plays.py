"""Play library for the existing-client CRQ motion.

A *play* is a trigger read from the client's CRQ questionnaire plus the SKU we
lead with when that trigger is present.  Every play's win rate is measured from
history (closed deals with existing clients, created after their CRQ was
submitted) rather than assumed.  Plays whose trigger is merely an *absence*
(no insurance, no IR retainer, stale VAPT, no SOC, no certification) lost far
more often than they won when reps pitched them, so they are kept on an
explicit avoid-list instead of being recommended.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .. import config as C

MONTHS = {m: i for i, m in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}

REGULATOR_SKU = {
    "RBI": "rbi_cyber", "SEBI": "sebi_cyber", "IRDAI": "irdai_cyber", "DPDPA": "dpdpa", "PCI SSC": "pci_dss",
    "HIPAA": "hipaa", "GDPR": "gdpr", "Client-mandated SOC 2": "soc2_type2", "CERT-In": "vapt", "MeitY": "vapt",
    "NABH": "iso_27001",
}

# play_id: (label, family of SKUs that count as "this play" in history, how to pick the lead SKU)
PLAYS = {
    "underinsured": ("Sum insured below modelled annual loss", ["cyber_excess", "cyber_ins"]),
    "regulator": ("Regulator / mandate named in CRQ", sorted(set(REGULATOR_SKU.values()))),
    "identity_endpoint": ("MFA or EDR coverage below 70%", ["managed_edr", "edr", "xdr", "edr_xdr"]),
    "third_party": ("More than 100 critical vendors", ["vendor_risk", "gordon_vendor_risk", "tprm_tool"]),
    "policy_renewal": ("Cyber policy renews in the next 4 months", ["cyber_ins", "cyber_excess"]),
    "pillar_expansion": ("Expansion inside a pillar the client already buys", None),
}

AVOID = {
    "no_insurance": ("No cyber insurance at all", ["cyber_ins", "cyber_standalone", "cyber_first_party", "cyber_third_party"]),
    "no_ir": ("No IR retainer", ["ir_retainer", "ir_emergency", "tabletop", "breach_coach"]),
    "vapt_stale": ("VAPT older than 12 months", ["vapt", "pentest_web", "pentest_cloud", "pentest_ad", "red_team"]),
    "no_soc": ("No 24x7 monitoring", ["managed_soc", "managed_siem", "gordon_soc", "gordon_ai_soc"]),
    "no_cert": ("No certification held", ["iso_27001", "soc2_type1", "soc2_type2", "pci_dss"]),
}


def months_to_renewal(month_name, ref: pd.Timestamp) -> float:
    if pd.isna(month_name) or month_name not in MONTHS:
        return np.nan
    return ((MONTHS[month_name] - ref.month - 1) % 12) + 1


def active_triggers(r: pd.Series, ref: pd.Timestamp) -> dict[str, str]:
    """Return {trigger_id: human-readable evidence} for one CRQ response."""
    t = {}
    insured = r.get("cyber_insurance_in_place") == "Yes"
    si, eal = r.get("cyber_sum_insured_inr_cr"), r.get("estimated_annual_loss_inr_cr")
    if insured and pd.notna(si) and pd.notna(eal) and si < eal:
        t["underinsured"] = f"sum insured INR {si:.1f} Cr vs modelled annual loss INR {eal:.1f} Cr"
    regs = [x.strip() for x in str(r.get("regulators") or "").split(";") if x.strip() and x.strip() != "None"]
    regs = [x for x in regs if x in REGULATOR_SKU]
    if regs:
        t["regulator"] = "named " + " and ".join(regs) + " as a mandate"
    mfa, edr = r.get("mfa_coverage_pct"), r.get("edr_coverage_pct")
    weak = []
    if pd.notna(mfa) and mfa < 70:
        weak.append(f"MFA on {mfa:.0f}% of users")
    if pd.notna(edr) and edr < 70:
        weak.append(f"EDR on {edr:.0f}% of endpoints")
    if weak:
        t["identity_endpoint"] = " and ".join(weak)
    v = r.get("critical_vendors")
    if pd.notna(v) and v > 100:
        t["third_party"] = f"{int(v)} critical third-party vendors"
    mtr = months_to_renewal(r.get("policy_renewal_month"), ref)
    if insured and pd.notna(mtr) and mtr <= 4:
        t["policy_renewal"] = f"cyber policy renews in {r.get('policy_renewal_month')} ({int(mtr)} month{'s' if mtr > 1 else ''} away)"
    return t


def absence_gaps(r: pd.Series, ref: pd.Timestamp) -> list[str]:
    g = []
    if r.get("cyber_insurance_in_place") == "No":
        g.append("no_insurance")
    if r.get("ir_retainer_in_place") == "No":
        g.append("no_ir")
    lv = r.get("last_vapt_date")
    if pd.isna(lv) or (ref - lv).days > 365:
        g.append("vapt_stale")
    sm = r.get("soc_monitoring")
    if pd.isna(sm) or sm == "In-house, business hours":
        g.append("no_soc")
    if pd.isna(r.get("certifications_held")):
        g.append("no_cert")
    return g


def regulator_lead_sku(r: pd.Series) -> str | None:
    regs = [x.strip() for x in str(r.get("regulators") or "").split(";")]
    for x in regs:
        if x in REGULATOR_SKU:
            return REGULATOR_SKU[x]
    return None


# ============================================================================ evidence
def play_win_rates(deals: pd.DataFrame, crq: pd.DataFrame, line_items: pd.DataFrame, prior_weight: float = 20.0) -> pd.DataFrame:
    """Measure each play (and each avoid-gap) on history.

    Population: closed deals with an existing client (account already had a win),
    created after the client's CRQ was submitted.  A deal 'ran play X' if play X's
    trigger was active on the CRQ in force at the time and the deal's primary SKU
    belongs to X's SKU family.  Win rates are smoothed toward the population mean.
    """
    D = deals[~deals["is_excluded"]]
    wins = D[D["is_won"]]
    first_win = wins.groupby("account_id")["booking_date"].min()
    closed = D[(D["is_won"] | D["is_lost"])].copy()
    closed = closed[closed["account_id"].map(first_win) < closed["create_date"]]
    q = crq.sort_values("submitted_date")
    m = pd.merge_asof(closed.sort_values("create_date"), q, left_on="create_date", right_on="submitted_date",
                      by="account_id", direction="backward", suffixes=("", "_crq"))
    m = m[m["submitted_date"].notna()].copy()
    li_w = line_items.merge(wins[["deal_id", "account_id", "booking_date", "pillar"]], on="deal_id")
    rows = []
    for _, r in m.iterrows():
        trig = active_triggers(r, r["create_date"])
        gaps = absence_gaps(r, r["create_date"])
        owned = set(li_w.loc[(li_w["account_id"] == r["account_id"]) & (li_w["booking_date"] < r["create_date"]), "pillar"])
        sku = r["primary_sku_code"]
        ran = None
        for pid, (_, fam) in PLAYS.items():
            if pid == "pillar_expansion":
                continue
            if pid in trig and sku in fam:
                ran = pid
                break
        if ran is None:
            for gid, (_, fam) in AVOID.items():
                if gid in gaps and sku in fam:
                    ran = "avoid:" + gid
                    break
        if ran is None and r["pillar"] in owned:
            ran = "pillar_expansion"
        rows.append({"deal_id": r["deal_id"], "play": ran or "other", "is_won": r["is_won"],
                     "amount_inr": r["amount_inr"], "channel": r["channel"]})
    ev = pd.DataFrame(rows)
    base = ev["is_won"].mean()
    t = ev.groupby("play").agg(deals=("deal_id", "size"), wins=("is_won", "sum"), raw_win_rate=("is_won", "mean"))
    t["smoothed_win_rate"] = (t["wins"] + prior_weight * base) / (t["deals"] + prior_weight)
    t["population_win_rate"] = base
    t["label"] = [PLAYS.get(p, AVOID.get(p.replace("avoid:", ""), ("Other cross-sell", None)))[0] for p in t.index]
    return t.sort_values("smoothed_win_rate", ascending=False), ev
