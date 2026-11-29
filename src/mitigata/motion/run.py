"""Part C runner: the existing-client CRQ motion, end to end on a raw export.

    python -m mitigata.motion.run --raw data/raw/<export>.xlsx --out outputs/part_c [--llm] [--top 20]

Steps (all deterministic unless --llm):
  1. clean the raw export (mitigata.clean)
  2. measure play win rates on history                     -> play_evidence.csv
  3. point-in-time panel; fit the model; compare it with random,
     rule-based and play-based ranking; leakage checks        -> validation_*.csv, propensity_*.csv
  4. score every CRQ client (rule-based account score x value of
     the lead play), pick SKU / owner, queue with holdout     -> target_list.csv, target_list_full.csv
  5. call-note signals for context                          -> note_signal_validation.csv
  6. call scripts + LinkedIn sequences for the top N          -> outreach/*.md, outreach_assets.csv
  7. desk workload, FTE scenarios, funnel sizing, holdout     -> desk_*.csv, motion_sizing.csv, holdout_design.csv,
                                                               weekly_scorecard.csv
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
from . import economics as E, llm, outreach as O, plays as P, scoring as S, signals as G, validation as V

BASE_FTE = 4               # existing-client desk size (bottom-up workload, economics.py)
HOLDOUT_SHARE = 0.20       # share of the first two waves deferred to the end of the queue (wait-list holdout)
HOLDOUT_SEED = 27
WAVE_STARTS = [("Wave 1", "2026-11-02"), ("Wave 2", "2026-11-30"), ("Wave 3", "2026-12-28"), ("Wave 4", "2027-01-25")]


def wave_of(d: pd.Timestamp) -> str:
    w = "Wave 1"
    for name, start in WAVE_STARTS:
        if d >= pd.Timestamp(start):
            w = name
    return w


def assign_queue(sc: pd.DataFrame) -> pd.DataFrame:
    """Rank order, then a stratified random 20% of the first two waves is deferred
    to the end of the queue as a wait-list holdout (worked from Wave 4 onwards)."""
    sched = E.schedule(len(sc), BASE_FTE)
    early = pd.Series(False, index=sc.index)
    early.iloc[: len(sched)] = [t < pd.Timestamp(WAVE_STARTS[2][1]) for t in sched]
    rng = np.random.default_rng(HOLDOUT_SEED)
    hold = pd.Series(False, index=sc.index)
    for pod, g in sc[early].groupby("owner_pod"):
        k = int(round(len(g) * HOLDOUT_SHARE))
        hold.loc[rng.choice(g.index.to_numpy(), size=k, replace=False)] = True
    sc = sc.assign(holdout=hold)
    q = pd.concat([sc[~sc["holdout"]], sc[sc["holdout"]]])
    q["queue_position"] = np.arange(1, len(q) + 1)
    sched = E.schedule(len(q), BASE_FTE)
    q["first_touch_week"] = list(sched) + [pd.NaT] * (len(q) - len(sched))
    q["wave"] = [wave_of(t) if pd.notna(t) else "Not reached by 26 Feb" for t in q["first_touch_week"]]
    return q.reset_index(drop=True)


def weekly_scorecard(q: pd.DataFrame) -> pd.DataFrame:
    f = E.FUNNEL["base"]
    w = q.dropna(subset=["first_touch_week"]).groupby("first_touch_week").size().cumsum()
    rows = []
    for wk, cum in w.items():
        rows.append({"week_starting": wk.date(), "wave": wave_of(wk), "accounts_touched_cum_target": int(cum),
                     "reached_cum_target": int(round(cum * f["reach"])),
                     "meetings_cum_target": int(round(cum * f["reach"] * f["meeting"])),
                     "opportunities_cum_target": int(round(cum * f["reach"] * f["meeting"] * f["opportunity"])),
                     "accounts_touched_actual": "", "reached_actual": "", "meetings_actual": "", "opportunities_actual": "",
                     "pipeline_created_inr_actual": "", "won_inr_actual": "", "holdout_opps_actual": ""})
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
    q = assign_queue(sc)
    q.to_csv(out / "target_list_full.csv", index=False)
    cols = ["rank", "queue_position", "wave", "first_touch_week", "holdout", "account_id", "account_name", "segment", "industry",
            "owner_pod", "owner_name", "lead_sku", "lead_sku_name", "lead_play_label", "trigger_signal", "why_now", "second_sku",
            "play_win_rate", "lead_sku_typical_value_inr", "rule_points", "model_propensity", "priority_score", "do_not_lead_with",
            "open_deals_now", "note_signal_summary"]
    q[cols].to_csv(out / "target_list.csv", index=False)
    vres = V.compare(d, crq, data["accounts"], panel, play_rates)
    for k, v in vres.items():
        v.to_csv(out / f"validation_{k}.csv", index=False)
    log["steps"]["scoring_s"] = round(time.time() - t, 1)

    # ---- outreach for the top N
    t = time.time()
    wins = d[~d["is_excluded"] & d["is_won"]]
    wins_li = li.merge(wins[["deal_id", "account_id", "booking_date"]], on="deal_id")
    pname = data["products"].set_index("sku_code")["product_name"]
    pillar = data["products"].set_index("sku_code")["pillar"]
    assets, usage_total = [], {"input_tokens": 0, "output_tokens": 0, "calls": 0, "accepted": 0, "rejected": 0}
    for n_, (_, r) in enumerate(q[~q["holdout"]].head(top).iterrows(), 1):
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
        a["queue_position"] = n_
        (out / "outreach" / f"{n_:02d}_{a['account_id']}.md").write_text(O.to_markdown(a), encoding="utf-8")
    pd.DataFrame(assets).to_csv(out / "outreach_assets.csv", index=False)
    (out / "outreach" / "ALL_TOP_ACCOUNTS.md").write_text("\n\n---\n\n".join(O.to_markdown(a) for a in assets), encoding="utf-8")
    log["steps"]["outreach_s"] = round(time.time() - t, 1)
    log["llm"] = {"enabled": bool(use_llm and llm.available()), **usage_total,
                  "actual_cost_usd": round(llm.cost_usd(usage_total["input_tokens"], usage_total["output_tokens"]), 4),
                  "estimate_if_enabled": llm.estimate_run_cost(assets)}

    # ---- sizing, capacity scenarios, holdout and measurement
    res, monthly = {}, None
    for scen in E.FUNNEL:
        r_, m_ = E.size(q, d, play_ev, BASE_FTE, scen)
        res[scen] = r_
        if scen == "base":
            monthly = m_
    pd.DataFrame(res.values()).to_csv(out / "motion_sizing.csv", index=False)
    mlong = monthly.melt(id_vars="owner_pod", var_name="month", value_name="inr").groupby(["owner_pod", "month"], sort=False)["inr"].sum().reset_index()
    mlong.rename(columns={"owner_pod": "pod"}).assign(scenario="base").to_csv(out / "motion_monthly_by_pod.csv", index=False)
    fte_rows = [E.size(q, d, play_ev, fte, "base")[0] | {"label": lab} for lab, fte in E.FTE_SCENARIOS.items()]
    pd.DataFrame(fte_rows).to_csv(out / "desk_fte_scenarios.csv", index=False)
    E.workload_table().to_csv(out / "desk_workload.csv", index=False)
    n_hold, n_treat_early = int(q["holdout"].sum()), int((~q["holdout"] & q["wave"].isin(["Wave 1", "Wave 2"])).sum())
    pillar = data["products"].set_index("sku_code")["pillar"]
    elig = q[q["holdout"] | (~q["holdout"] & q["wave"].isin(["Wave 1", "Wave 2"]))]
    mix = elig["lead_sku"].map(pillar).value_counts(normalize=True)
    bl = E.holdout_baselines(d, mix, 84)
    fb = E.FUNNEL["base"]
    p_opp = fb["reach"] * fb["meeting"] * fb["opportunity"]
    cyc = E.cycle_days(d)
    win_84 = float(elig.loc[~elig["holdout"], "play_win_rate"].mul(1 + (E.channel_lift(play_ev) - 1) * fb["channel_lift"]).clip(upper=0.85).mean())         * p_opp * float((cyc <= 84 - E.DAYS_TO_OPPORTUNITY).mean())
    hd = E.holdout_design(n_treat_early, n_hold, [
        {"metric": "Opened a deal in the lead SKU's pillar within 84 days", "role": "Primary", "baseline": bl["pillar"],
         "expected_lift": p_opp * (1 - bl["pillar"]),
         "derivation": f"motion opportunity rate {p_opp:.3f} x (1 - baseline): only treatment accounts without an organic deal add lift"},
        {"metric": "Opened any new deal within 84 days", "role": "Secondary", "baseline": bl["any"],
         "expected_lift": p_opp * (1 - bl["any"]), "derivation": f"{p_opp:.3f} x (1 - baseline)"},
        {"metric": "Opened a deal within 84 days that was won", "role": "Secondary (low power)", "baseline": bl["won"],
         "expected_lift": win_84 * (1 - bl["won"]),
         "derivation": "opportunity rate x win rate x share of existing-client cycles within 70 days x (1 - baseline)"},
    ])
    hd.to_csv(out / "holdout_design.csv", index=False)
    weekly_scorecard(q).to_csv(out / "weekly_scorecard.csv", index=False)
    params = {"funnel": E.FUNNEL, "existing_client_channel_win_lift": round(E.channel_lift(play_ev), 3), "base_fte": BASE_FTE,
              "desk_hours_per_account": E.hours_per_account(), "productive_hours_per_fte_week": E.productive_hours_per_fte_week(),
              "required_fte_900_accounts_12_weeks": E.required_fte(900), "days_to_opportunity": E.DAYS_TO_OPPORTUNITY,
              "create_to_won_days_p50": float(np.median(E.cycle_days(d))), "holdout_accounts": n_hold, "holdout_share": HOLDOUT_SHARE,
              "ranking_method": S.RANKING_METHOD}
    summary = {
        "snapshot": str(C.SNAPSHOT_DATE.date()), "clients_scored": int(len(sc)),
        "accounts_scheduled": int(q["first_touch_week"].notna().sum()), "holdout_accounts": n_hold,
        "lead_play_mix": q["lead_play"].value_counts().to_dict(),
        "propensity_validation": val, "sizing_params": params, "motion_base": res["base"],
        "validation_comparison": vres["comparison"].set_index("method")[["auc", "precision_top_20", "lift_top_20", "bookings_per_account_top_20"]].round(4).to_dict("index"),
        "fy27_incremental_cr": {s_: round(res[s_]["fy27_incremental_inr"] / C.CR, 2) for s_ in E.FUNNEL},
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
    print(json.dumps({k: s[k] for k in ["clients_scored", "accounts_scheduled", "fy27_incremental_cr", "assets_generated",
                                        "asset_validation_failures", "runtime_s"]}, indent=2))


if __name__ == "__main__":
    main()
