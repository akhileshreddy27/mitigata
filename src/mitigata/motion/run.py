"""Part C runner: the existing-client CRQ motion, end to end on a raw export.

    python -m mitigata.motion.run --raw data/raw/<export>.xlsx --out outputs/part_c [--llm] [--top 20]

Steps (all deterministic unless --llm):
  1. clean the raw export (mitigata.clean)
  2. measure play win rates on history                 -> play_evidence.csv
  3. build point-in-time panel, fit + validate propensity -> model_validation.json, propensity_*.csv
  4. score every CRQ client, pick lead play / SKU / owner -> target_list_full.csv, target_list.csv
  5. pull latest call-note signals for context          -> note_signal_validation.csv
  6. generate call scripts + LinkedIn sequences (top N)  -> outreach/*.md, outreach_assets.csv
  7. size the motion (funnel x win rate x value x timing) -> motion_sizing.csv, weekly_scorecard.csv
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from .. import clean as CL
from .. import config as C
from . import llm, outreach as O, plays as P, scoring as S, signals as G

WAVES = [("Wave 1", pd.Timestamp("2026-11-02"), 300), ("Wave 2", pd.Timestamp("2026-12-01"), 300), ("Wave 3", pd.Timestamp("2027-01-04"), 300)]
FUNNEL = {  # scenario -> reach, meeting|reach, opportunity|meeting, channel lift share, incrementality
    "low": {"reach": 0.50, "meeting": 0.45, "opportunity": 0.60, "channel_lift": 0.0, "incremental": 0.60},
    "base": {"reach": 0.60, "meeting": 0.55, "opportunity": 0.70, "channel_lift": 0.5, "incremental": 0.75},
    "high": {"reach": 0.70, "meeting": 0.60, "opportunity": 0.75, "channel_lift": 1.0, "incremental": 0.85},
}
DAYS_TO_OPPORTUNITY = 14


def size_motion(targets: pd.DataFrame, deals: pd.DataFrame, play_ev: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    D = deals[~deals["is_excluded"]]
    ec = D[D["is_won"] & (D["channel"] == "Existing Client")]
    cyc = (ec["booking_date"] - ec["create_date"]).dt.days.to_numpy()
    ev_ch = play_ev.groupby(play_ev["channel"] == "Existing Client")["is_won"].mean()
    full_lift = float(ev_ch.get(True, 1) / play_ev["is_won"].mean())
    months = list(C.REMAINING_MONTHS)
    rows, monthly = [], []
    for scen, f in FUNNEL.items():
        lift = 1 + (full_lift - 1) * f["channel_lift"]
        start = 0
        for wave, wdate, n in WAVES:
            t = targets.iloc[start:start + n]
            start += n
            p_opp = f["reach"] * f["meeting"] * f["opportunity"]
            win = (t["play_win_rate"] * lift).clip(upper=0.85)
            exp_wins = p_opp * win
            opp_date = wdate + pd.Timedelta(days=DAYS_TO_OPPORTUNITY)
            close = opp_date + pd.to_timedelta(cyc, unit="D")
            share = {m: float(((close >= m) & (close < m + pd.DateOffset(months=1))).mean()) for m in months}
            in_fy = sum(share.values())
            val = (exp_wins * t["lead_sku_typical_value_inr"]).sum() * f["incremental"]
            rows.append({"scenario": scen, "wave": wave, "start": wdate.date(), "accounts": len(t),
                         "opportunities": p_opp * len(t), "expected_wins": exp_wins.sum(),
                         "avg_win_rate": float(win.mean()), "incremental_bookings_if_all_close_inr": val,
                         "share_closing_by_31_mar": in_fy, "fy27_incremental_bookings_inr": val * in_fy})
            for m in months:
                for pod, g in t.groupby("owner_pod"):
                    gv = (p_opp * (g["play_win_rate"] * lift).clip(upper=0.85) * g["lead_sku_typical_value_inr"]).sum() * f["incremental"]
                    monthly.append({"scenario": scen, "wave": wave, "pod": pod, "month": m.strftime("%b-%y"), "inr": gv * share[m]})
    params = {"funnel": FUNNEL, "existing_client_channel_win_lift": round(full_lift, 3),
              "days_to_opportunity": DAYS_TO_OPPORTUNITY, "create_to_won_days_p50": float(np.median(cyc)),
              "waves": [(w, str(d.date()), n) for w, d, n in WAVES]}
    return pd.DataFrame(rows), pd.DataFrame(monthly), params


def weekly_scorecard(sizing: pd.DataFrame) -> pd.DataFrame:
    """The weekly view a pod manager reviews, with targets for the base case."""
    b = sizing[sizing["scenario"] == "base"]
    f = FUNNEL["base"]
    rows = []
    for w, (wave, wdate, n) in enumerate(WAVES):
        for k in range(4):
            wk = wdate + pd.Timedelta(days=7 * k)
            frac = (k + 1) / 4
            rows.append({"week_starting": wk.date(), "wave": wave,
                         "accounts_touched_target": int(round(n * frac)),
                         "reached_target": int(round(n * frac * f["reach"])),
                         "meetings_target": int(round(n * frac * f["reach"] * f["meeting"])),
                         "opportunities_target": int(round(n * max(frac - 0.25, 0) * f["reach"] * f["meeting"] * f["opportunity"])),
                         "accounts_touched_actual": "", "reached_actual": "", "meetings_actual": "", "opportunities_actual": "",
                         "pipeline_created_inr_actual": "", "won_inr_actual": ""})
    return pd.DataFrame(rows)


def run(raw: str, out: str, use_llm: bool = False, top: int = 20, data: dict | None = None) -> dict:
    t0 = time.time()
    out = Path(out)
    (out / "outreach").mkdir(parents=True, exist_ok=True)
    data = data if data is not None else CL.run(raw)
    d, crq, li = data["deals"], data["crq"], data["line_items"]
    log = {"steps": {}}

    t = time.time()
    play_rates, play_ev = P.play_win_rates(d, crq, li)
    play_rates.to_csv(out / "play_evidence.csv")
    log["steps"]["play_evidence_s"] = round(time.time() - t, 1)

    t = time.time()
    panel = S.build_panel(d, crq, data["accounts"])
    model, val, lift, coefs = S.fit_propensity(panel)
    lift.to_csv(out / "propensity_quintile_lift.csv", index=False)
    coefs.to_csv(out / "propensity_coefficients.csv", index=False)
    rb = S.ranking_backtest(d, crq, data["accounts"], li, panel, model)
    rb.to_csv(out / "ranking_backtest.csv", index=False)
    log["steps"]["propensity_s"] = round(time.time() - t, 1)

    t = time.time()
    sc = S.score_clients(d, crq, data["accounts"], li, data["reps"], data["contacts"], data["products"], model, play_rates, play_ev)
    sig = G.extract_all(data["call_notes"])
    G.validate(sig, d).to_csv(out / "note_signal_validation.csv", index=False)
    sc = sc.merge(G.latest_by_account(sig, d), on="account_id", how="left")
    W = [w for w, _, n in WAVES for _ in range(n)]
    sc["wave"] = [W[i] if i < len(W) else "Backlog" for i in range(len(sc))]
    sc.to_csv(out / "target_list_full.csv", index=False)
    cols = ["rank", "wave", "account_id", "account_name", "segment", "industry", "owner_pod", "owner_name",
            "lead_sku", "lead_sku_name", "lead_play_label", "trigger_signal", "why_now", "second_sku",
            "play_win_rate", "lead_sku_typical_value_inr", "propensity", "priority_score", "do_not_lead_with",
            "open_deals_now", "note_signal_summary"]
    sc[sc["wave"] != "Backlog"][cols].to_csv(out / "target_list.csv", index=False)
    log["steps"]["scoring_s"] = round(time.time() - t, 1)

    # ---- outreach for the top N
    t = time.time()
    wins = d[~d["is_excluded"] & d["is_won"]]
    wins_li = li.merge(wins[["deal_id", "account_id", "booking_date"]], on="deal_id")
    pname = data["products"].set_index("sku_code")["product_name"]
    pillar = data["products"].set_index("sku_code")["pillar"]
    assets, usage_total = [], {"input_tokens": 0, "output_tokens": 0, "calls": 0, "accepted": 0, "rejected": 0}
    for _, r in sc.head(top).iterrows():
        contact = S.select_contact(r["account_id"], pillar.get(r["lead_sku"], "Security"), data["contacts"], r["respondent_contact_id"])
        owned = wins_li[wins_li["account_id"] == r["account_id"]].sort_values("booking_date", ascending=False)["sku_code"].map(pname).dropna().unique().tolist()
        a = O.build_assets(r, contact, owned, O.peer_count(r, wins_li, data["accounts"]))
        a["text_source"] = "template"
        a["validation_issues"] = "; ".join(O.validate_asset(a))
        if use_llm and llm.available():
            new, u = llm.rewrite(a)
            usage_total["calls"] += 1
            usage_total["input_tokens"] += u.get("input_tokens", 0)
            usage_total["output_tokens"] += u.get("output_tokens", 0)
            if new is not None:
                cand = {**a, **new}
                if not O.validate_rewrite(a, cand):
                    a = {**cand, "text_source": f"llm:{u.get('model')}", "li1_chars": len(cand["linkedin_1_connection_note"])}
                    usage_total["accepted"] += 1
                else:
                    usage_total["rejected"] += 1
        assets.append(a)
        (out / "outreach" / f"{a['rank']:02d}_{a['account_id']}.md").write_text(O.to_markdown(a), encoding="utf-8")
    pd.DataFrame(assets).to_csv(out / "outreach_assets.csv", index=False)
    (out / "outreach" / "ALL_TOP_ACCOUNTS.md").write_text("\n\n---\n\n".join(O.to_markdown(a) for a in assets), encoding="utf-8")
    log["steps"]["outreach_s"] = round(time.time() - t, 1)
    log["llm"] = {"enabled": bool(use_llm and llm.available()), **usage_total,
                  "actual_cost_usd": round(llm.cost_usd(usage_total["input_tokens"], usage_total["output_tokens"]), 4),
                  "estimate_if_enabled": llm.estimate_run_cost(assets)}

    # ---- sizing and measurement
    sizing, monthly, params = size_motion(sc[sc["wave"] != "Backlog"], d, play_ev)
    sizing.to_csv(out / "motion_sizing.csv", index=False)
    monthly.groupby(["scenario", "pod", "month"], sort=False)["inr"].sum().reset_index().to_csv(out / "motion_monthly_by_pod.csv", index=False)
    weekly_scorecard(sizing).to_csv(out / "weekly_scorecard.csv", index=False)

    summary = {
        "snapshot": str(C.SNAPSHOT_DATE.date()), "clients_scored": int(len(sc)), "accounts_in_waves": int((sc["wave"] != "Backlog").sum()),
        "lead_play_mix": sc[sc["wave"] != "Backlog"]["lead_play"].value_counts().to_dict(),
        "propensity_validation": val, "sizing_params": params,
        "fy27_incremental_cr": {s: round(sizing.loc[sizing["scenario"] == s, "fy27_incremental_bookings_inr"].sum() / C.CR, 2) for s in FUNNEL},
        "assets_generated": len(assets), "asset_validation_failures": int(sum(bool(a["validation_issues"]) for a in assets)),
        "runtime_s": round(time.time() - t0, 1), **log,
    }
    (out / "run_summary.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--raw", required=True)
    ap.add_argument("--out", default="outputs/part_c")
    ap.add_argument("--llm", action="store_true", help="polish copy with Claude (needs anthropic SDK + credentials)")
    ap.add_argument("--top", type=int, default=20)
    a = ap.parse_args()
    s = run(a.raw, a.out, a.llm, a.top)
    print(json.dumps({k: s[k] for k in ["clients_scored", "accounts_in_waves", "fy27_incremental_cr", "assets_generated",
                                        "asset_validation_failures", "runtime_s"]}, indent=2))


if __name__ == "__main__":
    main()
