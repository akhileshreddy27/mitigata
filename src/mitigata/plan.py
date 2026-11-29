"""Part B: motion sizing (plan on a page) and target lists for the two new-logo motions.

Each motion's FY27 contribution is computed from the data with its assumptions
written next to it.  The existing-client motion's number comes from Part C
(motion/run.py) so there is one source of truth for it.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as C

SLA_START = pd.Timestamp("2026-11-16")

MESSAGE_SKU = [  # first match wins
    (r"iso 27001", "iso_27001"), (r"soc 2", "soc2_type2"), (r"rbi audit|vapt|pentest", "vapt"),
    (r"managed soc", "managed_soc"), (r"ransomware|dfir", "ir_retainer"), (r"dpdp", "dpdpa"),
    (r"red team", "red_team"), (r"ai risk", "gordon_risk"), (r"cyber insurance", "cyber_ins"),
]


def sku_from_message(msg) -> str | None:
    import re
    m = str(msg or "").lower()
    for pat, sku in MESSAGE_SKU:
        if re.search(pat, m):
            return sku
    return None


# ============================================================================ M2 LinkedIn speed-to-lead
def linkedin_speed_to_lead(leads: pd.DataFrame, deals: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    nj = leads[~leads["is_junk"]].copy()
    bands = [-1, 15, 60, 240, 1440, 1e9]
    nj["band"] = pd.cut(nj["first_response_minutes"], bands, labels=False)
    conv = nj.groupby("band")["lead_status"].apply(lambda s: (s == "Converted").mean())
    fy = nj[nj["created_at"] >= C.FY_START]
    per_month = len(fy) / 7
    mix = fy["band"].value_counts(normalize=True).sort_index()
    c0 = float((mix * conv.reindex(mix.index)).sum())
    c1 = float(0.3 * conv[0] + 0.7 * conv[1])  # SLA: every genuine lead touched within 60 minutes
    D = deals.set_index("deal_id")
    cv = leads[leads["converted_deal_id"].notna()]
    cd = D.reindex(cv["converted_deal_id"])
    closed = cd[cd["is_won"] | cd["is_lost"]]
    win = float(closed["is_won"].mean())
    val = float(cd.loc[cd["is_won"], "amount_inr"].median())
    w = cd[cd["is_won"]]
    cyc = (w["booking_date"] - w["create_date"]).dt.days.dropna().to_numpy()
    rows = []
    for scen, causal in [("low", 0.25), ("base", 0.5), ("high", 0.75)]:
        tot = 0.0
        for m in pd.date_range(SLA_START, "2027-03-01", freq="MS").union([SLA_START]):
            frac = 0.5 if m == SLA_START else 1.0
            extra_deals = per_month * frac * (c1 - c0) * causal
            create = m + pd.Timedelta(days=7)
            share = float(((create + pd.to_timedelta(cyc, unit="D")) <= C.FY_END).mean())
            tot += extra_deals * win * val * share
        rows.append({"scenario": scen, "causal_share_of_gap": causal, "fy27_incremental_inr": tot})
    months_live = 4.5   # 16 Nov - 31 Mar
    extra = per_month * months_live * (c1 - c0)
    funnel = pd.DataFrame([
        {"stage": "Genuine LinkedIn leads, 16 Nov - 31 Mar", "base": per_month * months_live, "basis": f"{per_month:.0f} a month (FY27 average, junk removed)"},
        {"stage": "Converted to a deal today (no SLA)", "base": per_month * months_live * c0, "basis": f"{c0:.1%} today's response-time mix"},
        {"stage": "Converted with the 60-minute SLA", "base": per_month * months_live * c1, "basis": f"{c1:.1%} (30% answered in 15 min, 70% in 15-60 min)"},
        {"stage": "Extra deals, all of the gap", "base": extra, "basis": "difference"},
        {"stage": "Extra deals credited to speed (base: half)", "base": extra * 0.5, "basis": "the other half may be lead quality"},
        {"stage": "Extra wins", "base": extra * 0.5 * win, "basis": f"{win:.1%} lead-deal win rate"},
        {"stage": "Extra bookings, eventual (INR Cr)", "base": extra * 0.5 * win * val / C.CR, "basis": f"INR {val / 1e5:.2f} lakh median won lead deal"},
        {"stage": "Extra bookings closing by 31 Mar (INR Cr)", "base": float(pd.DataFrame(rows).set_index("scenario").at["base", "fy27_incremental_inr"]) / C.CR,
         "basis": f"{np.median(cyc):.0f}-day median cycle"},
    ])
    facts = {"funnel": funnel, "genuine_leads_per_month": per_month, "current_conversion": c0, "sla_conversion": c1,
             "lead_deal_win_rate": win, "lead_deal_median_won_inr": val, "lead_deal_median_cycle_days": float(np.median(cyc))}
    return pd.DataFrame(rows), facts


# ============================================================================ M4 Enterprise late-stage deal desk
def enterprise_deal_desk(scored_open: pd.DataFrame, rb: float, top_n: int = 40) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Top-40 Enterprise Procurement / Negotiation deals.  The uplift is applied in
    the model's probability space and then calibrated with the same block-B
    back-test ratio the forecast uses, so it cannot double count the forecast."""
    e = scored_open[(scored_open["pod"] == "Enterprise Pod") & scored_open["stage"].isin(["Procurement", "Negotiation"]) & ~scored_open["is_stale"]]
    e = e.sort_values("amount_inr", ascending=False).head(top_n)
    rows = []
    for scen, uplift in [("low", 0.02), ("base", 0.05), ("high", 0.08)]:
        rows.append({"scenario": scen, "win_prob_uplift_pts": uplift * 100,
                     "fy27_incremental_inr": float((e["amount_inr"] * uplift * e["p_close_by_mar"]).sum() * rb)})
    funnel = pd.DataFrame([
        {"stage": "Deals in the desk (Enterprise, Procurement / Negotiation, live, top 40 by value)", "base": len(e), "basis": "scored_open_deals.csv"},
        {"stage": "Open value (INR Cr)", "base": e["amount_inr"].sum() / C.CR, "basis": "line-item value"},
        {"stage": "Expected wins already in the forecast", "base": float((e["p_win"] * e["p_close_by_mar"]).sum() * rb), "basis": f"model x {rb:.3f} calibration"},
        {"stage": "Bookings already in the forecast (INR Cr)", "base": float((e["expected_fy27_inr"]).sum() * rb / C.CR), "basis": "block B, calibrated"},
        {"stage": "Extra expected wins from +5 pts", "base": float((0.05 * e["p_close_by_mar"]).sum() * rb), "basis": "uplift x timing x calibration"},
        {"stage": "Extra bookings by 31 Mar (INR Cr)", "base": rows[1]["fy27_incremental_inr"] / C.CR, "basis": "M3 base"},
    ])
    return pd.DataFrame(rows), e, funnel


def outbound_refocus_table(d: pd.DataFrame, campaigns: pd.DataFrame) -> pd.DataFrame:
    """Outbound calling campaigns: what each list returns per closed deal and per rupee."""
    D = d[~d["is_excluded"]]
    c = D[(D["channel"] == "Outbound Calling") & (D["is_won"] | D["is_lost"])]
    t = c.groupby("campaign_id").agg(closed_deals=("deal_id", "size"), win_rate=("is_won", "mean"),
                                     won_inr=("amount_inr", lambda s: s[c.loc[s.index, "is_won"]].sum()))
    cm = campaigns.set_index("campaign_id")
    t = t[t.index.isin(cm[cm["campaign_type"] == "Outbound Calling"].index)]
    t.insert(0, "campaign", cm.loc[t.index, "campaign_name"])
    t["spend_inr"] = cm.loc[t.index, "spend_inr"]
    t["won_per_rupee"] = t["won_inr"] / t["spend_inr"]
    t["plan"] = ["Keep: regulated BFSI list" if "BFSI" in n else "Keep: SaaS compliance list" if "SaaS" in n else "Halve; hours move to the existing-client desk" for n in t["campaign"]]
    return t.reset_index()


# ============================================================================ new-logo target lists
def new_logo_lists(d: pd.DataFrame, accounts: pd.DataFrame, leads: pd.DataFrame, contacts: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Rank non-client accounts for LinkedIn and outbound calling.

    Score = historical new-business win rate of the account's (industry x segment)
    cell on that channel, smoothed, x median new-business deal value for the
    segment, x a 'why now' multiplier (recent genuine LinkedIn form fill, or a
    past loss for timing / budget reasons more than 90 days ago).
    Validated out-of-time: cell rates learned on deals closed in FY26 are used to
    rank deals closed in FY27 (AUC reported)."""
    from sklearn.metrics import roc_auc_score

    D = d[~d["is_excluded"]]
    acc = accounts[~accounts["is_test"] & ~accounts["is_duplicate_account"]].set_index("account_id")
    clients = set(D.loc[D["is_won"], "account_id"])
    nb = D[(D["deal_type"] == "New Business") & (D["is_won"] | D["is_lost"])].copy()
    nb["industry"] = nb["account_id"].map(acc["industry"])
    nb["segment"] = nb["account_id"].map(acc["segment"])
    out, validation = {}, {}
    open_acc = set(D.loc[D["is_open"], "account_id"])
    # why-now signals
    gl = leads[~leads["is_junk"] & (leads["created_at"] > C.SNAPSHOT_DATE - pd.Timedelta(days=120)) & (leads["lead_status"] != "Converted")]
    dom = acc["domain"].str.lower()
    dom_to_acc = dict(zip(dom.values, dom.index))
    gl = gl.assign(account_id=gl["email"].astype("string").str.split("@").str[-1].str.lower().map(dom_to_acc))
    recent_lead = gl.dropna(subset=["account_id"]).sort_values("created_at").groupby("account_id").tail(1).set_index("account_id")
    lost_tb = D[D["is_lost"] & D["lost_reason_clean"].isin(["Timing", "No budget"]) & (D["closed_date"] < C.SNAPSHOT_DATE - pd.Timedelta(days=90))]
    lost_tb = lost_tb.sort_values("closed_date").groupby("account_id").tail(1).set_index("account_id")
    for channel in ["LinkedIn", "Outbound Calling"]:
        x = nb[nb["channel"] == channel]
        base = x["is_won"].mean()
        tr, te = x[x["closed_date"] < C.FY_START], x[x["closed_date"] >= C.FY_START]
        cell_tr = tr.groupby(["industry", "segment"])["is_won"].agg(["sum", "size"])
        rate_tr = (cell_tr["sum"] + 20 * base) / (cell_tr["size"] + 20)
        p = te.set_index(["industry", "segment"]).index.map(lambda k: rate_tr.get(k, base))
        validation[channel] = {"train_deals": len(tr), "test_deals": len(te), "auc_out_of_time": float(roc_auc_score(te["is_won"], p))}
        cell = x.groupby(["industry", "segment"])["is_won"].agg(["sum", "size"])
        rate = (cell["sum"] + 20 * base) / (cell["size"] + 20)
        val = x[x["is_won"]].groupby("segment")["amount_inr"].median()
        cand = acc[~acc.index.isin(clients) & ~acc.index.isin(open_acc)].copy()
        if channel == "LinkedIn":
            cand = cand[cand["region"] == "India"] if False else cand
        cand["cell_win_rate"] = [rate.get((i, s), base) for i, s in zip(cand["industry"], cand["segment"])]
        cand["typical_value_inr"] = cand["segment"].map(val).fillna(val.median())
        why, mult = [], []
        for a in cand.index:
            if a in recent_lead.index:
                why.append(f"LinkedIn form fill on {recent_lead.at[a, 'created_at'].date()}: \"{recent_lead.at[a, 'message'][:70]}\"")
                mult.append(1.5)
            elif a in lost_tb.index:
                why.append(f"Lost {lost_tb.at[a, 'primary_sku_code']} on {lost_tb.at[a, 'closed_date'].date()} for {lost_tb.at[a, 'lost_reason_clean'].lower()}; revisit")
                mult.append(1.2)
            else:
                why.append("ICP fit only")
                mult.append(1.0)
        cand["why_now"] = why
        cand["score"] = cand["cell_win_rate"] * cand["typical_value_inr"] * np.array(mult)
        # lead SKU = most-won new-business SKU on this channel for the industry
        top_sku = x[x["is_won"]].groupby(["industry", "primary_sku_code"]).size().reset_index(name="n").sort_values("n").groupby("industry").tail(1).set_index("industry")["primary_sku_code"]
        cand["lead_sku"] = cand["industry"].map(top_sku).fillna(x[x["is_won"]]["primary_sku_code"].mode().iloc[0])
        # if the prospect told us what they want (form-fill message), lead with that instead
        asked = recent_lead["message"].map(sku_from_message).dropna()
        hit = cand.index.isin(asked.index)
        cand.loc[hit, "lead_sku"] = asked.reindex(cand.index[hit]).values
        if channel == "Outbound Calling":
            # calling works for regulated BFSI / SaaS-type buyers; skip the cells we are shrinking
            cand = cand[~(cand["industry"].eq("Manufacturing") | cand["region"].eq("International"))]
        cand = cand.sort_values("score", ascending=False).head(300)
        cand["rank"] = np.arange(1, len(cand) + 1)
        persona = {"LinkedIn": ["CISO", "Head of Information Security", "CIO", "CTO", "Founder / CEO"],
                   "Outbound Calling": ["CISO", "Head of Information Security", "IT Security Manager", "Compliance Manager", "CIO"]}[channel]
        cc = contacts[contacts["account_id"].isin(cand.index) & contacts["job_title"].isin(persona)].copy()
        cc["r"] = cc["job_title"].map({t: i for i, t in enumerate(persona)})
        cc = cc.sort_values("r").groupby("account_id").head(1).set_index("account_id")
        cand["contact"] = (cc["first_name"] + " " + cc["last_name"]).reindex(cand.index)
        cand["contact_title"] = cc["job_title"].reindex(cand.index)
        cand["route_to_pod"] = np.where(cand["region"] == "International", "International Pod",
                                        cand["segment"].map({"Enterprise": "Enterprise Pod", "Mid-Market": "Mid-Market Pod"}).fillna("SMB Pod"))
        out[channel] = cand.reset_index()[["rank", "account_id", "account_name", "industry", "segment", "region", "is_regulated",
                                           "account_tier", "route_to_pod", "lead_sku", "cell_win_rate", "typical_value_inr",
                                           "why_now", "contact", "contact_title", "score"]]
    return out, validation
