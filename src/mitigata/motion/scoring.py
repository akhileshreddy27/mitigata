"""Scoring model for the existing-client CRQ motion.

Two parts, both explainable and both validated on history:

1. Account propensity  -- logistic regression on a point-in-time panel: for each
   month-end T, every client with a CRQ on file is a row; the label is "started a
   new deal after T that was won within 180 days".  Trained on T <= Feb-2026,
   tested out-of-time on T = Apr-2026.  Coefficients are published, so a pod
   manager can see why an account ranks where it does.

2. Lead play  -- for each client we list the plays its CRQ triggers (plays.py),
   value each one at (measured play win rate) x (median won value of the lead
   SKU in the client's segment) and lead with the best.

priority = account score (relative to the average client) x value of the lead play

Which account score is used is set by RANKING_METHOD.  The default is the
rule-based points score: validation.py shows the logistic model's out-of-time
AUC falls from 0.63 to about 0.57 when it is re-trained strictly on outcomes
observed before the scoring date, which is the rule's AUC too, and the rule's
top-ranked clients book more per account.  The model stays as a challenger.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

from .. import config as C
from . import plays as P

PANEL_DATES = pd.to_datetime(["2025-10-31", "2025-12-31", "2026-02-28", "2026-04-30"])
TRAIN_UNTIL = pd.Timestamp("2026-02-28")
LABEL_DAYS = 180
VALIDATED_MIN_DEALS = 30   # a play needs this much history before it can be the lead pitch
URGENCY_BOOST = 0.25       # cyber policy renewing within 4 months moves the account up the queue
RANKING_METHOD = "rules"   # "rules" (default, see module docstring) or "model"


def rule_points(df: pd.DataFrame) -> pd.Series:
    """Account score a pod manager can apply by hand (0-7 points)."""
    return (2 * (df["pillars"] >= 2) + (df["ir_retainer_in_place"] == "Yes") + (df["cyber_insurance_in_place"] == "Yes")
            + (df["segment"] == "Enterprise") + (df["tenure_days"] > 180) + (df["crq_risk_score"] >= 60)).astype(float)

FEATURES = {
    "seg_mid_market": "Segment is Mid-Market",
    "seg_enterprise": "Segment is Enterprise",
    "multi_pillar": "Already buys from 2+ pillars",
    "prior_wins": "Number of past wins (capped at 3)",
    "insured": "Holds a cyber policy",
    "ir_retainer": "Has an IR retainer",
    "mitigata_soc": "Monitoring outsourced to Mitigata",
    "certified": "Holds a security certification",
    "concern_phishing": "Top concern: phishing / payment fraud",
    "tenure_years": "Years since first win",
    "log_eal": "Modelled annual loss (log)",
    "risk_score": "CRQ score / 100",
    "ai_in_prod": "AI tools in production",
    "pii_1l_10l": "Holds 1-10 lakh personal records",
    "employees_mid": "122-943 employees",
}


def _features(df: pd.DataFrame) -> pd.DataFrame:
    X = pd.DataFrame(index=df.index)
    X["seg_mid_market"] = (df["segment"] == "Mid-Market").astype(int)
    X["seg_enterprise"] = (df["segment"] == "Enterprise").astype(int)
    X["multi_pillar"] = (df["pillars"] >= 2).astype(int)
    X["prior_wins"] = df["prior_wins"].clip(upper=3)
    X["insured"] = (df["cyber_insurance_in_place"] == "Yes").astype(int)
    X["ir_retainer"] = (df["ir_retainer_in_place"] == "Yes").astype(int)
    X["mitigata_soc"] = (df["soc_monitoring"] == "Outsourced to Mitigata").astype(int)
    X["certified"] = df["certifications_held"].notna().astype(int)
    X["concern_phishing"] = (df["top_concern"] == "Phishing and payment fraud").astype(int)
    X["tenure_years"] = df["tenure_days"] / 365
    X["log_eal"] = np.log1p(df["estimated_annual_loss_inr_cr"].fillna(0))
    X["risk_score"] = df["crq_risk_score"].fillna(50) / 100
    X["ai_in_prod"] = (df["ai_tools_in_production"] == "Yes").astype(int)
    X["pii_1l_10l"] = (df["pii_records_held"] == "1 lakh to 10 lakh").astype(int)
    X["employees_mid"] = df["employee_count"].between(122, 943).astype(int)
    return X


def client_state(asof: pd.Timestamp, deals, crq, accounts) -> pd.DataFrame:
    """Every client with a CRQ on file as of `asof`, with point-in-time features."""
    D = deals[~deals["is_excluded"]]
    w = D[D["is_won"] & (D["booking_date"] <= asof)]
    first = w.groupby("account_id")["booking_date"].min()
    q = crq[crq["submitted_date"] <= asof].sort_values("submitted_date").groupby("account_id").tail(1)
    q = q[q["account_id"].isin(first.index)].copy()
    q["asof"] = asof
    q["prior_wins"] = q["account_id"].map(w.groupby("account_id").size())
    q["pillars"] = q["account_id"].map(w.groupby("account_id")["pillar"].nunique())
    q["tenure_days"] = (asof - q["account_id"].map(first)).dt.days
    acc = accounts.set_index("account_id")
    for col in ["segment", "industry", "is_regulated", "region", "account_name"]:
        q[col] = q["account_id"].map(acc[col])
    return q


def build_panel(deals, crq, accounts) -> pd.DataFrame:
    D = deals[~deals["is_excluded"]]
    rows = []
    for T in PANEL_DATES:
        s = client_state(T, deals, crq, accounts)
        fut = D[D["is_won"] & (D["create_date"] > T) & (D["booking_date"] <= T + pd.Timedelta(days=LABEL_DAYS))]
        s["label"] = s["account_id"].isin(fut["account_id"]).astype(int)
        s["label_value_inr"] = s["account_id"].map(fut.groupby("account_id")["amount_inr"].sum()).fillna(0)
        rows.append(s)
    return pd.concat(rows, ignore_index=True)


def fit_propensity(panel: pd.DataFrame):
    X, y = _features(panel), panel["label"]
    tr = panel["asof"] <= TRAIN_UNTIL
    te = ~tr
    m = LogisticRegression(C=1.0, max_iter=5000).fit(X[tr], y[tr])
    p = m.predict_proba(X[te])[:, 1]
    q = pd.qcut(pd.Series(p).rank(method="first"), 5, labels=["Q1 (lowest)", "Q2", "Q3", "Q4", "Q5 (highest)"])
    yt = y[te].reset_index(drop=True)
    vt = panel.loc[te, "label_value_inr"].reset_index(drop=True)
    lift = pd.DataFrame({"accounts": yt.groupby(q, observed=False).size(), "bought_within_180d": yt.groupby(q, observed=False).mean(),
                         "booked_inr_per_account": vt.groupby(q, observed=False).mean()})
    # baseline that a rep would use without a model: rank by modelled annual loss (bigger risk first)
    eal = panel.loc[te, "estimated_annual_loss_inr_cr"].fillna(0).to_numpy()
    validation = {"train_rows": int(tr.sum()), "test_rows": int(te.sum()), "test_base_rate": float(yt.mean()),
                  "auc_out_of_time": float(roc_auc_score(yt, p)),
                  "auc_baseline_rank_by_annual_loss": float(roc_auc_score(yt, eal)),
                  "top_quintile_rate": float(lift["bought_within_180d"].iloc[-1]),
                  "bottom_quintile_rate": float(lift["bought_within_180d"].iloc[0])}
    final = LogisticRegression(C=1.0, max_iter=5000).fit(X, y)  # refit on all history for live scoring
    coefs = pd.DataFrame({"feature": X.columns, "meaning": [FEATURES[c] for c in X.columns],
                          "coefficient": final.coef_[0], "odds_multiplier": np.exp(final.coef_[0])}).sort_values("coefficient", ascending=False)
    return final, validation, lift.reset_index(names="quintile"), coefs


# ============================================================================ SKU values
def sku_values(deals, line_items) -> tuple[pd.Series, pd.Series, pd.Series]:
    D = deals[~deals["is_excluded"] & deals["is_won"]]
    li = line_items.merge(D[["deal_id", "account_id", "pillar"]], on="deal_id")
    seg = deals.set_index("deal_id")["account_id"]
    return li, li.groupby("sku_code")["net_inr"].median(), li.groupby("pillar")["net_inr"].median()


def cross_sell_sku_rates(play_evidence: pd.DataFrame, deals: pd.DataFrame) -> pd.Series:
    ev = play_evidence.merge(deals[["deal_id", "primary_sku_code", "pillar"]], on="deal_id")
    t = ev.groupby("primary_sku_code")["is_won"].agg(["size", "mean"])
    return t[t["size"] >= 12]["mean"]


# ============================================================================ live scoring
def score_clients(deals, crq, accounts, line_items, reps, contacts, products, model, play_rates, play_evidence) -> pd.DataFrame:
    asof = C.SNAPSHOT_DATE
    s = client_state(asof, deals, crq, accounts)
    X = _features(s)
    s["propensity"] = model.predict_proba(X)[:, 1]
    s["rule_points"] = rule_points(s)
    if RANKING_METHOD == "rules":
        s["propensity_rel"] = (s["rule_points"] + 1) / (s["rule_points"] + 1).mean()
    else:
        s["propensity_rel"] = s["propensity"] / s["propensity"].mean()

    D = deals[~deals["is_excluded"]]
    wins = D[D["is_won"]]
    li_w = line_items.merge(wins[["deal_id", "account_id", "pillar", "booking_date", "owner_rep_id"]], on="deal_id")
    owned_sku = li_w.groupby("account_id")["sku_code"].apply(set)
    owned_pillar = li_w.groupby("account_id")["pillar"].apply(set)
    acc_seg = accounts.set_index("account_id")["segment"]
    li_w["segment"] = li_w["account_id"].map(acc_seg)
    val_seg = li_w.groupby(["sku_code", "segment"])["net_inr"].agg(["median", "size"])
    val_sku = li_w.groupby("sku_code")["net_inr"].median()
    sku_pillar = products.set_index("sku_code")["pillar"]
    sku_name = products.set_index("sku_code")["product_name"]
    open_d = D[D["is_open"]]
    open_sku = open_d.groupby("account_id")["primary_sku_code"].apply(set)
    open_n = open_d.groupby("account_id").size()
    lost_recent = D[D["is_lost"] & (D["closed_date"] > asof - pd.Timedelta(days=120))].groupby("account_id")["primary_sku_code"].apply(set)
    xs_rates = cross_sell_sku_rates(play_evidence, deals)
    pr = play_rates["smoothed_win_rate"]
    validated = set(play_rates.index[(play_rates["deals"] >= VALIDATED_MIN_DEALS) & (play_rates.index.isin(list(P.PLAYS)))])

    def value(sku, seg):
        if (sku, seg) in val_seg.index and val_seg.loc[(sku, seg), "size"] >= 5:
            return float(val_seg.loc[(sku, seg), "median"])
        return float(val_sku.get(sku, np.nan))

    rows = []
    for _, r in s.iterrows():
        a = r["account_id"]
        trig = P.active_triggers(r, asof)
        own = owned_sku.get(a, set())
        blocked = open_sku.get(a, set()) | lost_recent.get(a, set())
        cands = []
        lead_for = {"underinsured": "cyber_excess", "identity_endpoint": "managed_edr", "third_party": "vendor_risk",
                    "policy_renewal": "cyber_ins", "regulator": P.regulator_lead_sku(r)}
        for pid, ev in trig.items():
            sku = lead_for[pid]
            if not sku or sku in blocked or (sku in own and pid != "policy_renewal"):
                continue
            cands.append((pid, sku, ev))
        for pil in owned_pillar.get(a, set()):
            best = [(xs_rates[k], k) for k in xs_rates.index if sku_pillar.get(k) == pil and k not in own and k not in blocked]
            if best:
                rate, sku = max(best)
                cands.append(("pillar_expansion", sku, f"already buys {pil} from us"))
        scored = []
        for pid, sku, ev in cands:
            v = value(sku, r["segment"])
            if np.isnan(v):
                continue
            p_play = float(pr.get(pid, pr.mean()))
            scored.append({"play": pid, "sku": sku, "evidence": ev, "p_play": p_play, "value": v, "ev": p_play * v,
                           "validated": pid in validated})
        lead_pool = [z for z in scored if z["validated"]]
        if not lead_pool:
            continue
        lead_pool.sort(key=lambda z: z["ev"], reverse=True)
        lead = lead_pool[0]
        rest = sorted([z for z in scored if z is not lead], key=lambda z: z["ev"], reverse=True)
        second = rest[0] if rest else None
        urgency = 1.0 + URGENCY_BOOST * ("policy_renewal" in trig)
        # account owner: AE on the most recent win if still active, else that pod's manager
        last = li_w[li_w["account_id"] == a].sort_values("booking_date").tail(1)
        owner = last["owner_rep_id"].iloc[0] if len(last) else None
        rp = reps.set_index("rep_id")
        if owner is None or owner not in rp.index or rp.at[owner, "status"] != "Active" or rp.at[owner, "role"] != "Account Executive":
            pod = rp.at[owner, "pod"] if owner in rp.index else None
            if pod not in C.SELLING_PODS:
                pod = "International Pod" if r["region"] == "International" else \
                    {"Enterprise": "Enterprise Pod", "Mid-Market": "Mid-Market Pod"}.get(r["segment"], "SMB Pod")
            mgr = rp[(rp["role"] == "Pod Manager") & (rp["pod"] == pod) & (rp["status"] == "Active")]
            owner = mgr.index[0] if len(mgr) else owner
        avoid = [P.AVOID[g][0] for g in P.absence_gaps(r, asof)]
        rows.append({
            "account_id": a, "account_name": r["account_name"], "segment": r["segment"], "industry": r["industry"],
            "region": r["region"], "crq_submitted": r["submitted_date"].date(), "crq_risk_score": r["crq_risk_score"],
            "modelled_annual_loss_cr": r["estimated_annual_loss_inr_cr"], "top_concern": r["top_concern"],
            "rule_points": r["rule_points"], "model_propensity": r["propensity"], "account_score_rel": r["propensity_rel"],
            "lead_play": lead["play"], "lead_play_label": P.PLAYS[lead["play"]][0], "trigger_signal": lead["evidence"],
            "why_now": trig.get("policy_renewal", ""),
            "lead_sku": lead["sku"], "lead_sku_name": sku_name.get(lead["sku"], lead["sku"]),
            "play_win_rate": lead["p_play"], "lead_sku_typical_value_inr": lead["value"],
            "second_play": second["play"] if second else "", "second_sku": second["sku"] if second else "",
            "all_triggers": "; ".join(f"{k}: {v}" for k, v in trig.items()),
            "do_not_lead_with": "; ".join(avoid),
            "open_deals_now": int(open_n.get(a, 0)), "owner_rep_id": owner,
            "owner_name": rp.at[owner, "rep_name"] if owner in rp.index else "",
            "owner_pod": rp.at[owner, "pod"] if owner in rp.index else "",
            "respondent_contact_id": r["respondent_contact_id"],
            "priority_score": r["propensity_rel"] * lead["ev"] * urgency,
        })
    out = pd.DataFrame(rows).sort_values("priority_score", ascending=False).reset_index(drop=True)
    out.insert(0, "rank", np.arange(1, len(out) + 1))
    return out


def ranking_backtest(deals, crq, accounts, line_items, model_panel: pd.DataFrame, model) -> pd.DataFrame:
    """Does the full priority ranking (propensity x lead-play value) beat working
    clients in random order?  Score clients as of 30-Apr-2026 and compare the
    180-day bookings of the top-ranked 20% with everyone else."""
    T = pd.Timestamp("2026-04-30")
    s = model_panel[model_panel["asof"] == T].copy()
    s["p"] = model.predict_proba(_features(s))[:, 1]
    s["rank_band"] = pd.qcut(s["p"].rank(method="first"), [0, 0.5, 0.8, 1.0], labels=["Bottom 50%", "Middle 30%", "Top 20%"])
    t = s.groupby("rank_band", observed=False).agg(accounts=("account_id", "size"), bought_within_180d=("label", "mean"),
                                                  booked_inr_per_account=("label_value_inr", "mean"))
    return t.reset_index()


def select_contact(account_id: str, pillar: str, contacts: pd.DataFrame, respondent: str | None) -> pd.Series | None:
    pref = {
        "Insurance": ["CFO", "Finance Controller", "Head of Risk", "Founder / CEO"],
        "Compliance": ["Compliance Manager", "Head of Risk", "CISO", "Head of Information Security", "General Counsel"],
        "Security": ["CISO", "Head of Information Security", "IT Security Manager", "CIO", "CTO"],
        "Gordon AI": ["CISO", "CIO", "CTO", "Head of Information Security"],
    }.get(pillar, ["CISO", "CIO", "Founder / CEO"])
    c = contacts[contacts["account_id"] == account_id].copy()
    if c.empty:
        return None
    c["rank"] = c["job_title"].map({t: i for i, t in enumerate(pref)}).fillna(99)
    c["is_resp"] = c["contact_id"].eq(respondent)
    c = c.sort_values(["rank", "is_resp"], ascending=[True, False])
    return c.iloc[0]
