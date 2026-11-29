"""Existing-client motion economics: bottom-up workload, desk capacity scenarios,
throughput-based sizing, the full funnel, and the holdout measurement design.

The workload figures (minutes per task, productive hours) are ASSUMPTIONS, stated
here and editable in the capacity workbook's Desk tab.  Conversion rates, win
rates, deal values and cycle times come from the data.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from .. import config as C

# ---------------------------------------------------------------- workload assumptions (minutes)
DESK_TASKS = {  # existing-client desk (SDR) time per account worked
    "Account research and CRQ signal review": 15,
    "Call attempts (3 x 4 min incl. dialling, voicemail)": 12,
    "LinkedIn connection + 2 messages (3 x 4 min)": 12,
    "Follow-ups and replies (2 x 5 min)": 10,
    "Meeting booking and handoff note (only for the ~33% who meet)": 5,
    "CRM logging": 8,
}
AE_MIN_PER_MEETING = 80          # prep 20 + meeting 45 + follow-up / CRM 15, done by the account owner
HOURS_PER_WEEK = 40
LEAVE_AND_TRAINING = 0.15        # holidays, leave, training
INTERNAL_OVERHEAD = 0.25         # team meetings, admin, CRM hygiene outside account work
RAMP_WEEKS_AT_HALF = 2           # a redeployed SDR works at 50% for the first two weeks
OUTREACH_START = pd.Timestamp("2026-11-02")
OUTREACH_END = pd.Timestamp("2027-02-26")   # last first-touch date considered
DAYS_TO_OPPORTUNITY = 14
PROPOSAL_SHARE = 0.69            # share of existing-client opportunities that reach Scoping / proposal (stage history)

FUNNEL = {  # scenario -> reach, meeting|reach, opportunity|meeting, share of channel lift applied, incrementality
    "low": {"reach": 0.50, "meeting": 0.45, "opportunity": 0.60, "channel_lift": 0.0, "incremental": 0.60},
    "base": {"reach": 0.60, "meeting": 0.55, "opportunity": 0.70, "channel_lift": 0.5, "incremental": 0.75},
    "high": {"reach": 0.70, "meeting": 0.60, "opportunity": 0.75, "channel_lift": 1.0, "incremental": 0.85},
}
FTE_SCENARIOS = {"4 FTE (recommended, bottom-up)": 4, "8 FTE (original plan)": 8, "12 FTE (aggressive)": 12}


def hours_per_account() -> float:
    return sum(DESK_TASKS.values()) / 60


def productive_hours_per_fte_week() -> float:
    return HOURS_PER_WEEK * (1 - LEAVE_AND_TRAINING) * (1 - INTERNAL_OVERHEAD)


def weekly_capacity(fte: float, week_index: int) -> float:
    ramp = 0.5 if week_index < RAMP_WEEKS_AT_HALF else 1.0
    return fte * ramp * productive_hours_per_fte_week() / hours_per_account()


def schedule(n_eligible: int, fte: float) -> list[pd.Timestamp]:
    """First-touch week for each account in rank order, given desk throughput."""
    out, week, start = [], 0, OUTREACH_START
    while len(out) < n_eligible:
        wk = start + pd.Timedelta(days=7 * week)
        if wk > OUTREACH_END:
            break
        cap = int(round(weekly_capacity(fte, week)))
        out += [wk] * min(cap, n_eligible - len(out))
        week += 1
    return out


def channel_lift(play_ev: pd.DataFrame) -> float:
    g = play_ev.groupby(play_ev["channel"] == "Existing Client")["is_won"].mean()
    return float(g.get(True, 1) / play_ev["is_won"].mean())


def cycle_days(deals: pd.DataFrame) -> np.ndarray:
    D = deals[~deals["is_excluded"]]
    ec = D[D["is_won"] & (D["channel"] == "Existing Client")]
    return (ec["booking_date"] - ec["create_date"]).dt.days.to_numpy()


def size(ranked: pd.DataFrame, deals: pd.DataFrame, play_ev: pd.DataFrame, fte: float, scenario: str = "base") -> tuple[dict, pd.DataFrame]:
    f = FUNNEL[scenario]
    lift = 1 + (channel_lift(play_ev) - 1) * f["channel_lift"]
    cyc = cycle_days(deals)
    touch = schedule(len(ranked), fte)
    t = ranked.iloc[: len(touch)].copy()
    t["first_touch"] = touch
    p_opp = f["reach"] * f["meeting"] * f["opportunity"]
    t["win"] = (t["play_win_rate"] * lift).clip(upper=0.85)
    opp_date = t["first_touch"] + pd.Timedelta(days=DAYS_TO_OPPORTUNITY)
    months = list(C.REMAINING_MONTHS)
    shares = {}
    for od in opp_date.unique():
        close = od + pd.to_timedelta(cyc, unit="D")
        shares[od] = [float(((close >= m) & (close < m + pd.DateOffset(months=1))).mean()) for m in months]
    sh = np.array([shares[od] for od in opp_date])
    ev = p_opp * t["win"].to_numpy() * t["lead_sku_typical_value_inr"].to_numpy() * f["incremental"]
    monthly = pd.DataFrame(sh * ev[:, None], columns=[m.strftime("%b-%y") for m in months])
    monthly["owner_pod"] = t["owner_pod"].to_numpy()
    n = len(t)
    res = {
        "scenario": scenario, "fte": fte, "accounts_worked": n,
        "desk_hours": n * hours_per_account(), "ae_hours": n * f["reach"] * f["meeting"] * AE_MIN_PER_MEETING / 60,
        "reached": n * f["reach"], "meetings": n * f["reach"] * f["meeting"], "opportunities": n * p_opp,
        "proposals": n * p_opp * PROPOSAL_SHARE, "expected_wins": float(p_opp * t["win"].sum()),
        "avg_win_rate": float(t["win"].mean()), "avg_booking_value_inr": float(t["lead_sku_typical_value_inr"].mean()),
        "eventual_bookings_inr": float((p_opp * t["win"] * t["lead_sku_typical_value_inr"]).sum()),
        "incremental_eventual_inr": float(ev.sum()), "fy27_incremental_inr": float(monthly.drop(columns="owner_pod").sum().sum()),
        "last_first_touch": str(max(touch).date()) if touch else "",
    }
    res["fy27_incremental_per_fte_inr"] = res["fy27_incremental_inr"] / fte if fte else 0
    res["share_closing_by_31_mar"] = res["fy27_incremental_inr"] / res["incremental_eventual_inr"] if res["incremental_eventual_inr"] else 0
    return res, monthly


def required_fte(n_accounts: int, weeks: int = 12) -> float:
    """FTE needed to give n accounts a first touch within `weeks`, including ramp."""
    eff_weeks = weeks - RAMP_WEEKS_AT_HALF * 0.5
    return n_accounts * hours_per_account() / (productive_hours_per_fte_week() * eff_weeks)


def workload_table() -> pd.DataFrame:
    rows = [{"task": k, "minutes_per_account": v} for k, v in DESK_TASKS.items()]
    rows.append({"task": "Total desk time per account (hours)", "minutes_per_account": round(hours_per_account() * 60)})
    return pd.DataFrame(rows)


def _norm_cdf(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def holdout_design(nt: int, nc: int, metrics: list[dict]) -> pd.DataFrame:
    """Two-proportion test, alpha 0.05 two-sided.  MDE at 80% power = (1.96 + 0.84) x SE,
    SE = sqrt(p(1-p)(1/nt + 1/nc)) with p the holdout (business-as-usual) rate.
    Power for the expected lift = Phi(lift / SE - 1.96)."""
    rows = []
    for m in metrics:
        p = m["baseline"]
        se = math.sqrt(p * (1 - p) * (1 / nt + 1 / nc))
        lift = m["expected_lift"]
        rows.append({"metric": m["metric"], "role": m["role"], "holdout_baseline_rate": p, "treatment_accounts": nt, "holdout_accounts": nc,
                     "standard_error_pts": se * 100, "minimum_detectable_lift_pts": 2.8 * se * 100,
                     "expected_lift_pts": lift * 100, "power_for_expected_lift": _norm_cdf(lift / se - 1.96),
                     "how_expected_lift_is_derived": m["derivation"]})
    return pd.DataFrame(rows)


def holdout_baselines(deals: pd.DataFrame, pillar_mix: pd.Series, horizon_days: int = 84) -> dict:
    """Business-as-usual rates for clients over `horizon_days`, averaged over three historical dates.
    pillar_mix: share of holdout-eligible accounts by lead-SKU pillar (weights the pillar baseline)."""
    D = deals[~deals["is_excluded"]]
    any_, won_, pil_ = [], [], []
    for T in pd.to_datetime(["2026-02-28", "2026-04-30", "2026-06-30"]):
        cl = D[D["is_won"] & (D["booking_date"] <= T)]["account_id"].unique()
        f = D[(D["create_date"] > T) & (D["create_date"] <= T + pd.Timedelta(days=horizon_days)) & D["account_id"].isin(cl)]
        any_.append(np.isin(cl, f["account_id"]).mean())
        won_.append(np.isin(cl, f[f["is_won"]]["account_id"]).mean())
        by_p = f.groupby("pillar")["account_id"].nunique() / len(cl)
        pil_.append(float(sum(w * by_p.get(pl, 0.0) for pl, w in pillar_mix.items())))
    return {"any": float(np.mean(any_)), "won": float(np.mean(won_)), "pillar": float(np.mean(pil_))}
