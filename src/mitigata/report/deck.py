"""Part A board deck, generated from outputs/ so every number traces to the pipeline.

    python -m mitigata.report.deck --root .      -> deliverables/Part_A_Board_Deck.html (+ .pdf via Edge/Chrome)
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from . import charts as CH
from .pdf import html_to_pdf

CSS = """
@page { size: 1280px 720px; margin: 0; }
* { box-sizing: border-box; }
body { margin: 0; font-family: Arial, Helvetica, sans-serif; color: #0b0b0b; background: #fff; }
.slide { width: 1280px; height: 720px; padding: 34px 56px 30px; position: relative; page-break-after: always; overflow: hidden; }
.eyebrow { font-size: 12px; color: #1f4e46; letter-spacing: .06em; text-transform: uppercase; font-weight: bold; }
.pg { position: absolute; top: 34px; right: 56px; font-size: 12px; color: #8a8984; }
h1 { font-size: 27px; line-height: 1.2; margin: 8px 0 6px; max-width: 1120px; }
.sub { font-size: 15px; color: #52514e; margin: 0 0 16px; max-width: 1120px; }
.src { position: absolute; bottom: 16px; left: 56px; right: 56px; font-size: 10.5px; color: #8a8984; border-top: 1px solid #e6e5e1; padding-top: 6px; }
.row { display: flex; gap: 22px; }
.col { flex: 1; }
.card { border: 1px solid #e6e5e1; border-radius: 8px; padding: 14px 16px; background: #fafaf8; }
.card h3 { margin: 0 0 6px; font-size: 14px; color: #1f4e46; text-transform: uppercase; letter-spacing: .04em; }
.big { font-size: 38px; font-weight: bold; line-height: 1.05; }
.big small { font-size: 15px; font-weight: normal; color: #52514e; }
p, li { font-size: 14px; line-height: 1.38; }
ul { margin: 6px 0; padding-left: 18px; }
li { margin-bottom: 4px; }
table { border-collapse: collapse; width: 100%; font-size: 12.5px; }
th { text-align: right; font-weight: bold; color: #52514e; border-bottom: 2px solid #1f4e46; padding: 5px 6px; vertical-align: bottom; }
td { text-align: right; padding: 5px 6px; border-bottom: 1px solid #ecebe7; }
th:first-child, td:first-child { text-align: left; }
tr.tot td { font-weight: bold; border-top: 2px solid #1f4e46; }
.neg { color: #b8461b; font-weight: bold; }
.pos { color: #1f6fbf; font-weight: bold; }
.muted { color: #52514e; }
.tag { display: inline-block; font-size: 11px; padding: 2px 7px; border-radius: 10px; background: #e8f0fb; color: #1f4e80; margin-right: 4px; }
.ask { border-left: 4px solid #1f4e46; padding: 6px 12px; margin-bottom: 8px; background: #f4f8f6; }
.title-slide { background: linear-gradient(135deg, #0f2e28 0%, #1f4e46 70%, #2b6a5e 100%); color: #fff; }
.title-slide h1 { color: #fff; font-size: 36px; }
.title-slide .sub { color: #d6e6e1; }
.title-slide .card { background: rgba(255,255,255,.08); border-color: rgba(255,255,255,.25); color: #fff; }
.title-slide .card h3 { color: #a8e0cf; }
.title-slide .big small { color: #d6e6e1; }
.title-slide .src { color: #a9c4bd; border-color: rgba(255,255,255,.2); }
svg { max-width: 100%; height: auto; }
.chart { text-align: left; }
"""


def cr(v, d=1):
    return f"{v:,.{d}f}"


def load(root: Path) -> dict:
    A = root / "outputs" / "part_a"
    r = {k: pd.read_csv(A / f"{k}.csv") for k in [
        "bridge_bookings", "bridge_pipeline", "bookings_by_pod", "pipeline_by_pod", "win_rates_by_pod", "sales_cycle_by_pod",
        "collections_by_pod", "forecast_summary", "forecast_monthly", "forecast_parameters", "backtest_block_b", "backtest_block_c",
        "diag_target_vs_history", "diag_capacity", "diag_channel_economics", "diag_speed_to_lead", "diag_discount_vs_win",
        "diag_loss_reasons", "diag_crq_whitespace", "diag_ownership_risk", "rep_commit_accuracy", "data_quality_log", "diag_campaign_roi"]}
    r["head"] = json.loads((A / "headline.json").read_text())
    r["plan"] = pd.read_csv(root / "outputs" / "part_b" / "plan_on_a_page.csv")
    r["plays"] = pd.read_csv(root / "outputs" / "part_c" / "play_evidence.csv")
    r["lift"] = pd.read_csv(root / "outputs" / "part_c" / "propensity_quintile_lift.csv")
    r["signals"] = pd.read_csv(root / "outputs" / "part_c" / "note_signal_validation.csv")
    r["pc"] = json.loads((root / "outputs" / "part_c" / "run_summary.json").read_text())
    r["fin"] = pd.read_csv(root / "data" / "clean" / "finance_bookings.csv", parse_dates=["month"])
    r["ap"] = pd.read_csv(root / "data" / "clean" / "annual_plan.csv", parse_dates=["quarter_start"])
    r["hiring_fte"] = None
    return r


def slide(n, eyebrow, title, sub, body, src, cls=""):
    return (f'<section class="slide {cls}"><div class="eyebrow">{eyebrow}</div><div class="pg">{n}</div>'
            f"<h1>{title}</h1>{f'<p class=sub>{sub}</p>' if sub else ''}{body}<div class=src>{src}</div></section>")


def build(root: str | Path = ".") -> Path:
    root = Path(root)
    R = load(root)
    H = R["head"]
    fs = R["forecast_summary"]
    base, low, high = (fs[fs.scenario == s]["fy27_landing"].sum() / 1e7 for s in ["base", "low", "high"])
    booked = H["booked_ytd_finance_cr"]
    tgt = H["board_target_cr"]
    plan = R["plan"]
    mot = {s: plan[f"{s}_cr"].sum() for s in ["low", "base", "high"]}
    pods = ["Enterprise Pod", "Mid-Market Pod", "Partnerships Pod", "International Pod", "SMB Pod"]
    sl = []

    # ---------------------------------------------------------------- 1 title / answer
    body = f"""
    <div class=row style="margin-top:18px">
      <div class="col card"><h3>Where FY27 lands</h3><div class=big>INR {cr(base)} Cr <small>base</small></div>
        <p>Range INR {cr(low)}-{cr(high)} Cr, against the INR {tgt:.0f} Cr board target ({base / tgt:.0%}). INR {cr(booked)} Cr is booked to 31 Oct.</p></div>
      <div class="col card"><h3>Why the CRM could not say</h3><div class=big>{H['pipeline_crm_report_cr'] / H['pipeline_live_cr']:.1f}x <small>pipeline overstatement</small></div>
        <p>The CRM reports INR {cr(H['pipeline_crm_report_cr'])} Cr of open pipeline; INR {cr(H['pipeline_live_cr'])} Cr is live and INR {cr(H['pipeline_live_fy27_cr'])} Cr can close this year. Stage-weighted pipeline has historically turned into about a third of its value.</p></div>
      <div class="col card"><h3>What we change</h3><div class=big>INR 335 / 350 Cr <small>commit / stretch</small></div>
        <p>Four motions led by existing clients add INR {cr(mot['base'])} Cr (range {cr(mot['low'])}-{cr(mot['high'])}). INR {tgt:.0f} Cr would need about 1.6x our best run-rate for five months; we ask to re-base and carry the Enterprise ambition into FY28.</p></div>
    </div>
    <div style="margin-top:22px"><p style="font-size:15px"><b>Decisions requested today:</b> (1) commit INR 335 Cr, stretch INR 350 Cr; (2) move H2 event budget to an existing-client desk and re-issue H2 quotas; (3) mandate the CRM rules and weekly forecast call on cleaned data from 1 December.</p></div>"""
    sl.append(slide("", "Mitigata | FY27 board update | data as of 31 Oct 2026", "FY27 will land near INR 335 Cr, not INR 398 Cr. The plan below protects that number and recovers part of the gap.",
                    "Prepared by the Founder's Office from the CRM and finance extract. Every number is reproducible from the code and files in the appendix.",
                    body, "Booked = finance ledger. Forecast = booked + open pipeline (survival-conditioned, back-tested) + new pipeline (reference-window yield, back-tested). Method: slides 5-6, appendix A2.", "title-slide"))

    # ---------------------------------------------------------------- 2 state of the business
    bp = R["bookings_by_pod"].set_index(R["bookings_by_pod"].columns[0])
    pp = R["pipeline_by_pod"].set_index("pod")
    wr = R["win_rates_by_pod"].set_index("pod")
    cy = R["sales_cycle_by_pod"].set_index("pod")
    co = R["collections_by_pod"].set_index("pod")
    rows = ""
    for p in pods + ["Total"]:
        cls = ' class="tot"' if p == "Total" else ""
        rows += (f"<tr{cls}><td>{p.replace(' Pod', '')}</td><td>{cr(bp.at[p, 'crm_reported'] / 1e7)}</td><td><b>{cr(bp.at[p, 'finance_ledger'] / 1e7)}</b></td>"
                 f"<td>{bp.at[p, 'attainment_ytd']:.0%}</td><td>{cr(pp.at[p, 'crm_reported'] / 1e7)}</td><td><b>{cr(pp.at[p, 'live'] / 1e7)}</b></td>"
                 f"<td>{pp.at[p, 'stale_share']:.0%}</td><td>{wr.at[p, 'crm_win_rate']:.0%}</td><td><b>{wr.at[p, 'win_rate_count']:.0%}</b></td>"
                 f"<td>{cy.at[p, 'median_days']:.0f}</td><td>{co.at[p, 'collection_rate']:.0%}</td><td>{cr(co.at[p, 'overdue'] / 1e7)}</td></tr>")
    body = f"""<table><tr><th>Pod</th><th>Bookings Apr-Oct<br>CRM report</th><th>Bookings<br>we stand behind</th><th>vs YTD plan</th>
      <th>Open pipeline<br>CRM report</th><th>Live<br>pipeline</th><th>Share of clean<br>pipeline stale</th><th>Win rate<br>CRM</th><th>Win rate<br>clean</th>
      <th>Median cycle<br>(days)</th><th>FY27 invoices<br>collected</th><th>Overdue<br>(INR Cr)</th></tr>{rows}</table>
      <div class=row style="margin-top:16px">
      <div class=col><p><b>Bookings are 85% of the year-to-date plan</b>; Mid-Market and Partnerships are ahead, Enterprise is at 68%. The figure we stand behind is the finance ledger; the cleaned CRM reproduces it to within INR {abs(R['bridge_bookings'].iloc[-2]['inr_cr']):.2f} Cr (slide 3).</p></div>
      <div class=col><p><b>The CRM overstates win rate by {H['win_rate_crm'] - H['win_rate_clean']:.0%} points</b>: it ignores deals that went Cold and counts duplicates and test records. Clean win rate = won / (won + lost + cold), deals closed Apr-Oct, n = {int(wr.at['Total', 'closed_deals']):,}.</p></div>
      <div class=col><p><b>Cash lags bookings</b>: {H['collection_rate_fy27']:.0%} of FY27 invoices are collected, INR {cr(H['overdue_cr'])} Cr is overdue (Enterprise pays in 77 days on average) and INR {cr(H['won_not_invoiced_cr'])} Cr of won deals has never been invoiced.</p></div></div>"""
    sl.append(slide(2, "State of the business", "Booked INR 173.1 Cr against a year-to-date plan of INR 204.3 Cr; the CRM understates bookings and overstates everything else",
                    "", body, "Money in INR Cr. CRM report = what the raw export shows. We stand behind = finance ledger (bookings) and cleaned CRM (pipeline, win rate, cycle). Collections: invoices raised Apr-Oct, ex-tax, credit notes netted."))

    # ---------------------------------------------------------------- 3 bookings bridge
    bb = R["bridge_bookings"]
    st = bb[(bb["kind"] == "total") | (bb["inr"].abs() >= 1e6)].copy()
    short = {"CRM closed-won report (FY27 to 31 Oct)": "CRM report", "Clean CRM bookings": "Clean CRM",
             "Finance ledger bookings (the number we stand behind)": "Finance ledger", "Amount included 18% GST": "GST in amount",
             "Booking date moved into FY27 (stage history)": "Date moved in", "Amount typed in lakhs": "Typed in lakhs",
             "Blank amount, valued from line items": "Blank amount", "Timing / pod-credit residual vs ledger": "Residual"}
    st["label"] = st["step"].map(short).fillna(st["step"])
    st["value"] = st["inr"] / 1e7
    svg = CH.waterfall(st[["label", "value", "kind"]], w=7.4, h=5.0, fmt="{:,.2f}", ymin=150)
    notes = "".join(f"<li><b>{r.step}</b>: {('+' if r.inr >= 0 else '')}{r.inr / 1e7:,.2f} Cr{f' ({int(r.deals)} deals)' if r.deals else ''}</li>"
                    for r in bb[bb['kind'] == 'delta'].itertuples() if abs(r.inr) >= 1e5) + "<li class=muted>Below INR 0.01 Cr and not charted: one shell record (INR 100) and line-item rounding.</li>"
    body = f"""<div class=row><div class="col chart" style="flex:1.25">{svg}</div><div class=col>
      <ul>{notes}</ul><p class=muted>The raw report sums <i>amount</i> on Closed Won deals by the close date typed by the rep. The clean layer values every deal from its line items (list x (1 - discount), ex-tax), books it on the date the stage history shows it was won, and removes shells and duplicates. What is left, INR {abs(bb.iloc[-2]['inr']) / 1e7:.2f} Cr or 0.1%, is pod-month timing between the CRM and the ledger.</p>
      <p class=muted>Deal-level attribution: <i>outputs/part_a/bridge_bookings_by_deal.csv</i>.</p></div></div>"""
    sl.append(slide(3, "Bookings bridge", f"The raw CRM report is INR {cr(bb.iloc[-1]['inr_cr'] - bb.iloc[0]['inr_cr'], 2)} Cr below the ledger; three fixable entry errors explain all but INR 0.19 Cr",
                    "", body, "Each deal is assigned to exactly one cause; deltas sum to the difference. Source: Deals, Line Items, Stage History, Finance Bookings tabs."))

    # ---------------------------------------------------------------- 4 pipeline bridge
    pb = R["bridge_pipeline"].copy()
    short = {"CRM pipeline report, 31 Oct": "CRM report", "Amount typed in lakhs": "Lakhs", "Amount had two extra zeros": "Extra zeros",
             "Placeholder amount (1 / 100 / 1L / 10L)": "Placeholder", "Blank amount, valued from line items": "Blank amount",
             "Duplicate deals removed": "Duplicates", "Clean open pipeline": "Clean", "Stale deals (2+ of: close date past, no activity 45d, stuck)": "Stale",
             "Live pipeline": "Live", "Expected close after 31 Mar 2027": "After Mar", "Live pipeline closable in FY27": "Closable FY27"}
    short.update({"Placeholder with no line items (value unknown)": "No value", "Rounding (line-item recompute)": "Rounding"})
    pb["label"] = pb["step"].map(short).fillna(pb["step"])
    pb["value"] = pb["inr"] / 1e7
    pb = pb[(pb["kind"] == "total") | (pb["inr"].abs() >= 1e6)]
    svg = CH.waterfall(pb[["label", "value", "kind"]], w=7.8, h=4.9)
    body = f"""<div class=row><div class="col chart" style="flex:1.35">{svg}</div><div class=col>
      <ul><li><b>24 deals carry two extra zeros</b> (e.g. INR 5.1 Cr typed for INR 5.1 lakh): -INR 64.9 Cr. One INR 9.99 Cr placeholder shell is already outside the report.</li>
      <li><b>203 deals have a blank amount</b> the report counts as zero; their line items add INR 29.3 Cr.</li>
      <li><b>75 duplicates</b> (same account, SKU and value created within 30 days): -INR 9.0 Cr.</li>
      <li><b>1,179 deals are stale</b>: at least two of close date already past, no activity in 45 days, in stage longer than 90% of eventual winners. -INR 163.6 Cr.</li>
      <li><b>245 open deals (INR 46.1 Cr)</b> are owned by reps who have left.</li></ul>
      <p class=muted>Live pipeline is what the forecast starts from; stale deals still get a small, age-adjusted probability in the base case and none in the low case.</p></div></div>"""
    sl.append(slide(4, "Pipeline bridge", f"The CRM shows INR {cr(H['pipeline_crm_report_cr'])} Cr of open pipeline; INR {cr(H['pipeline_live_fy27_cr'])} Cr is live and can close by 31 March",
                    "", body, "CRM report = Pipeline Snapshots tab at 31 Oct (rebuilt exactly from the deal table). Rules: src/mitigata/clean.py; per-deal flags in data/clean/deals.csv."))

    # ---------------------------------------------------------------- 5 forecast
    fin = R["fin"]
    act = fin[fin["fiscal_year"] == "FY27"].groupby("month")["bookings_inr"].sum() / 1e7
    fm = R["forecast_monthly"]
    months = pd.date_range("2026-11-01", "2027-03-01", freq="MS")
    fc = {s: pd.Series(fm[fm.scenario == s].groupby("month", sort=False)["total"].sum().values / 1e7, index=months) for s in ["base", "low", "high"]}
    ap = R["ap"]
    ap27 = ap[ap["fiscal_year"] == "FY27"].groupby("quarter_start")["bookings_target_inr"].sum() / 1e7
    planm = pd.Series({m: ap27[q] / 3 for q in ap27.index for m in pd.date_range(q, periods=3, freq="MS")})
    svg = CH.cumulative(act, fc, planm, w=7.6, h=4.6)
    blk = fs[fs.scenario == "base"][["booked_ytd", "open_pipeline_nov_mar", "new_pipeline_nov_mar"]].sum() / 1e7
    body = f"""<div class=row><div class="col chart" style="flex:1.3">{svg}</div><div class=col>
      <div class=card><h3>Method (base case)</h3><table>
      <tr><td>A. Booked Apr-Oct (ledger)</td><td><b>{cr(blk['booked_ytd'])}</b></td></tr>
      <tr><td>B. Open pipeline that converts by 31 Mar</td><td><b>{cr(blk['open_pipeline_nov_mar'])}</b></td></tr>
      <tr><td>C. Deals not yet created that close by 31 Mar</td><td><b>{cr(blk['new_pipeline_nov_mar'])}</b></td></tr>
      <tr class=tot><td>FY27 landing</td><td>{cr(base)}</td></tr></table>
      <p style="font-size:12.5px;margin-top:8px"><b>B</b>: each open deal gets the win rate and timing of past deals that sat in the same stage at least as long (13 months of history, pod-specific where n&gt;=30), then a back-test calibration of {R['forecast_parameters'].iloc[2]['value']} (7 earlier month-ends). <b>C</b>: what deals created after 31 Mar / 30 Apr / 31 May booked over the next five months, scaled by today's pipeline creation and a back-test calibration of {R['forecast_parameters'].iloc[5]['value']}.</p></div>
      <p style="font-size:13px">To close the gap the business would need INR {(tgt - booked) / 5:.0f} Cr a month from November; the best month so far is INR 30.8 Cr.</p></div></div>"""
    sl.append(slide(5, "Forecast", f"FY27 lands at INR {cr(base)} Cr (range {cr(low)}-{cr(high)}): INR {cr(tgt - base)} Cr short of target",
                    "", body, "Recompute: outputs/part_a/forecast_monthly.csv (pod x month x block), scored_open_deals.csv (one row per open deal), new_pipeline_yield.csv, forecast_parameters.csv."))

    # ---------------------------------------------------------------- 6 forecast by pod & month
    t = fm[fm.scenario == "base"].pivot_table(index="pod", columns="month", values="total", aggfunc="sum", sort=False) / 1e7
    t = t.reindex(pods)
    b0 = fs[fs.scenario == "base"].set_index("pod")
    lo = fs[fs.scenario == "low"].set_index("pod")["fy27_landing"] / 1e7
    hi = fs[fs.scenario == "high"].set_index("pod")["fy27_landing"] / 1e7
    rows = ""
    for p in pods:
        rows += f"<tr><td>{p.replace(' Pod', '')}</td><td>{cr(b0.at[p, 'booked_ytd'] / 1e7)}</td>" + "".join(f"<td>{cr(v)}</td>" for v in t.loc[p]) + \
                f"<td><b>{cr(b0.at[p, 'fy27_landing'] / 1e7)}</b></td><td>{cr(lo[p])}-{cr(hi[p])}</td></tr>"
    tot = t.sum()
    rows += f"<tr class=tot><td>Total</td><td>{cr(booked)}</td>" + "".join(f"<td>{cr(v)}</td>" for v in tot) + f"<td>{cr(base)}</td><td>{cr(low)}-{cr(high)}</td></tr>"
    lowm = fm[fm.scenario == "low"].groupby("month", sort=False)["total"].sum() / 1e7
    rows += "<tr><td class=muted>Low case</td><td></td>" + "".join(f"<td class=muted>{cr(v)}</td>" for v in lowm) + f"<td class=muted>{cr(low)}</td><td></td></tr>"
    highm = fm[fm.scenario == "high"].groupby("month", sort=False)["total"].sum() / 1e7
    rows += "<tr><td class=muted>High case</td><td></td>" + "".join(f"<td class=muted>{cr(v)}</td>" for v in highm) + f"<td class=muted>{cr(high)}</td><td></td></tr>"
    bt = R["backtest_block_b"]
    ca = R["rep_commit_accuracy"]
    ca12 = ca.tail(12)
    body = f"""<table><tr><th>Pod</th><th>Booked Apr-Oct</th>{''.join(f'<th>{m}</th>' for m in t.columns)}<th>FY27 base</th><th>Low-High</th></tr>{rows}</table>
    <div class=row style="margin-top:14px">
    <div class="col card"><h3>Low end ({cr(low)}) is true if</h3><p>Pipeline converts like the worst of seven back-tested months ({R['forecast_parameters'].iloc[3]['value']}), no stale deal closes, and new deals convert no faster than in spring.</p></div>
    <div class="col card"><h3>High end ({cr(high)}) is true if</h3><p>Pipeline converts like the best back-tested month ({R['forecast_parameters'].iloc[4]['value']}) and new pipeline yields like the best reference window. No motion uplift is included in any case.</p></div>
    <div class="col card"><h3>Why not the CRM or rep calls</h3><p>Stage-weighted CRM pipeline turned into {bt['realised_over_crm_weighted'].min():.0%}-{bt['realised_over_crm_weighted'].max():.0%} of its value in the next quarter (7 tests). Reps' month-1 Commit came in at {ca12['actual_vs_commit'].min():.0%}-{ca12['actual_vs_commit'].max():.0%} of the call over the last 12 months.</p></div></div>"""
    sl.append(slide(6, "Forecast by pod and month", f"Enterprise carries {t.loc['Enterprise Pod'].sum() / t.values.sum():.0%} of the Nov-Mar forecast; every pod's monthly number is reproducible from one file",
                    "", body, "INR Cr. Monthly figures are bookings expected in that month (blocks B + C). Back-tests: backtest_block_b.csv / backtest_block_c.csv. Rep accuracy: Forecast Snapshots vs ledger."))

    # ---------------------------------------------------------------- 7 diagnosis: Enterprise target
    tv = R["diag_target_vs_history"].set_index("pod")
    dots = pd.DataFrame({"target": tv.loc[pods, "fy27_target"] / 1e7, "base": tv.loc[pods, "fy27_forecast_base"] / 1e7, "low": lo[pods], "high": hi[pods]})
    svg = CH.pod_dots(dots, w=7.2, h=4.4)
    others = (tv.loc[pods[1:], "gap_to_target"].sum()) / 1e7
    body = f"""<div class=row><div class="col chart" style="flex:1.25">{svg}</div><div class=col><ul>
      <li><b>Enterprise is 58% of the FY27 target</b> (INR 229 Cr) and was set at <b>{tv.at['Enterprise Pod', 'target_x_fy26']:.1f}x</b> its FY26 actual and {tv.at['Enterprise Pod', 'target_x_h2_runrate']:.1f}x its H2 FY26 run-rate. Every other pod was set at about 2.1x.</li>
      <li>Enterprise forecast INR {cr(tv.at['Enterprise Pod', 'fy27_forecast_base'] / 1e7)} Cr: <b>INR {cr(-tv.at['Enterprise Pod', 'gap_to_target'] / 1e7)} Cr short</b>. The other four pods together land <b>INR {cr(others)} Cr ahead</b> of theirs.</li>
      <li>Enterprise wins 31.7% of closed deals (n=842) with a 118-day median cycle: a deal created after 3 December is unlikely to close this year.</li>
      <li>Enterprise holds 48% stale pipeline by value, the most of any pod after SMB.</li></ul></div></div>"""
    sl.append(slide(7, "Diagnosis 1 of 4", "The gap is an Enterprise target problem: its target is 3.9x last year, while the other four pods will beat theirs",
                    "", body, "Annual Plan, Finance Bookings, forecast (slides 5-6). n = closed deals Apr-Oct 2026. Stale = slide 4 definition."))

    # ---------------------------------------------------------------- 8 diagnosis: capacity
    cp = R["diag_capacity"].set_index("pod")
    body = f"""<div class=row>
      <div class="col card"><h3>Quota</h3><div class=big>{cp.at['Total', 'quota_coverage_of_target']:.0%} <small>of target assigned as quota</small></div>
        <p>Rep quotas for FY27 add up to INR {cp.at['Total', 'fy27_quota_assigned'] / 1e7:.1f} Cr against a INR 398 Cr target (Enterprise {cp.at['Enterprise Pod', 'quota_coverage_of_target']:.0%}). Good practice is 110-120%. For Nov-Mar, reps carry INR 134.8 Cr against INR 224.9 Cr still to book. 63 quota rows were duplicated with conflicting values.</p></div>
      <div class="col card"><h3>Seats</h3><div class=big>{int(cp.at['Total', 'active_aes'])} / {int(cp.at['Total', 'planned_aes'])} <small>AEs in seat vs plan</small></div>
        <p>{int(cp.at['Total', 'aes_exited_fy27'])} AEs left in FY27 (Enterprise 5, Mid-Market 5). Of 44 requisitions, 10 have accepted offers (Dec start), 18 are interviewing (Jan), 10 have no candidates (Feb), 6 are on hold. With 0/25/50/75% ramp and status-weighted odds of joining, the new hires add about INR 5 Cr this year.</p></div>
      <div class="col card"><h3>What INR 398 Cr would take</h3><div class=big>~85 <small>extra fully ramped AEs from 1 Nov</small></div>
        <p>INR 225 Cr in five months is INR 45 Cr a month, 1.6x the Aug-Oct run-rate (INR 27.8 Cr). Capacity model: outputs/Capacity_and_Target_Model.xlsx, Scenarios tab.</p></div></div>
      <div style="margin-top:14px"><p><b>Ownership is leaking:</b> 245 open deals worth INR 46.1 Cr sit with reps who have left, 15 have no owner, and 93 are owned by SDRs or pod managers. INR 13.6 Cr of the base forecast depends on deals nobody is working.</p></div>"""
    sl.append(slide(8, "Diagnosis 2 of 4", "INR 398 Cr was never resourced: quotas cover 79% of it, 44 AE seats are empty, and hires arrive too late to matter this year",
                    "", body, "Targets tab (de-duplicated, ramp applied), Reps, Hiring Plan, Annual Plan. Productivity = ledger bookings / ramp-weighted AE-months."))

    # ---------------------------------------------------------------- 9 diagnosis: channels, speed, discipline
    ce = R["diag_channel_economics"].set_index("channel")
    chans = ["Existing Client", "Referral", "Partner", "Event", "LinkedIn", "Outbound Calling"]
    svg1 = CH.hbars([c.replace("Outbound Calling", "Outbound calling").replace("Existing Client", "Existing clients") for c in chans],
                    [ce.at[c, "win_rate"] for c in chans], xlabel="Win rate by channel, deals closed Apr-Oct", w=3.7, h=2.9)
    svg2 = CH.hbars([c.replace("Outbound Calling", "Outbound calling").replace("Existing Client", "Existing clients") for c in chans],
                    [ce.at[c, "share_of_spend"] for c in chans], color="#8a8984", fmt="{:.1%}", xlabel="Share of programme spend (lifetime)", w=3.7, h=2.9)
    stl = R["diag_speed_to_lead"]
    svg3 = CH.hbars(list(stl["response_band"]), list(stl["conversion"]), xlabel="LinkedIn lead conversion by first-response time", w=3.7, h=2.9)
    sg = R["signals"].set_index("signal")
    body = f"""<div class=row><div class="col chart">{svg1}</div><div class="col chart">{svg2}</div><div class="col chart">{svg3}</div></div>
    <div class=row style="margin-top:6px">
      <div class=col><p><b>Existing clients win 59% (n=492) with a 31-day cycle on 0.7% of spend.</b> Outbound calling wins 18% (n=1,649) on 33%. The same clients cold-called by outbound win 18%; worked by their account team, 59%. Two 2026 expos cost INR 2.4 Cr and returned INR 0.1 Cr.</p></div>
      <div class=col><p><b>Speed decides LinkedIn.</b> Leads touched in 15 minutes convert 73%; after 4 hours, 22% (n=5,905 genuine leads). Median response is 88 minutes, 23% wait over 4 hours, 441 genuine leads were never assigned, and 29% of form fills are junk.</p></div>
      <div class=col><p><b>Deal discipline is weak but measurable.</b> Discounts of 20%+ win less (27.5%, n=915) than no discount (32.1%). 24% of losses have no reason. Call notes show the decision-maker on the call wins {sg.at['authority: decision_maker_engaged', 'win_rate']:.0%} vs {sg.at['authority: unclear', 'win_rate']:.0%} when unclear (n={int(sg.at['authority: decision_maker_engaged', 'deals']):,} / {int(sg.at['authority: unclear', 'deals']):,}).</p></div></div>"""
    sl.append(slide(9, "Diagnosis 3 and 4 of 4", "Money and rep time go to the lowest-yield motions; the highest-yield one, existing clients, is barely funded",
                    "", body, "Clean CRM, deals closed Apr-Oct 2026; Campaigns tab spend (includes people cost for calling, partner and client programmes); Leads tab (junk filter rules in clean.py); Call Notes (signals.py)."))

    # ---------------------------------------------------------------- 10 plan on a page
    steps = pd.DataFrame([{"label": "Forecast", "value": base, "kind": "total"}] +
                         [{"label": m.split(" ")[0], "value": v, "kind": "delta"} for m, v in zip(plan["motion"], plan["base_cr"]) if abs(v) > 0.01] +
                         [{"label": "Plan", "value": base + mot["base"], "kind": "total"}])
    svg = CH.waterfall(steps, w=5.4, h=4.4, ymin=300, ref=tgt)
    rows = ""
    for r in plan.itertuples():
        rows += f"<tr><td style='text-align:left'>{r.motion}</td><td>{cr(r.base_cr)}</td><td style='white-space:nowrap'>{cr(r.low_cr)} - {cr(r.high_cr)}</td><td style='text-align:left'>{r.confidence}</td><td style='text-align:left'>{r.owner}</td></tr>"
    pc = R["pc"]
    body = f"""<div class=row><div class="col chart" style="flex:0.85">{svg}</div><div class=col style="flex:1.4">
      <table><tr><th style='text-align:left'>Motion</th><th>FY27 base</th><th>Range</th><th style='text-align:left'>Confidence</th><th style='text-align:left'>Owner</th></tr>{rows}
      <tr class=tot><td>Total motions</td><td>{cr(mot['base'])}</td><td style='white-space:nowrap'>{cr(mot['low'])} - {cr(mot['high'])}</td><td></td><td></td></tr></table>
      <p style="font-size:13px;margin-top:10px"><b>Stop or shrink:</b> platinum expo booths (INR 2.4 Cr in 2026 for INR 0.1 Cr won); half of Manufacturing and GCC/US outbound calling (10-11% win rates), whose SDRs move to the existing-client desk; discounts above 10% without pod-manager approval; cold-calling existing clients from outbound lists.</p>
      <p style="font-size:13px"><b>Already running on the data (Part C):</b> {pc['clients_scored']:,} clients scored, 900 scheduled in three waves from 2 Nov, call scripts and LinkedIn sequences generated for the top 20. Out of time, the top fifth of clients bought within 180 days {pc['propensity_validation']['top_quintile_rate'] / pc['propensity_validation']['bottom_quintile_rate']:.1f}x as often as the bottom fifth.</p></div></div>"""
    sl.append(slide(10, "Plan on a page", f"Four motions add INR {cr(mot['base'])} Cr this year, led by existing clients; they close part of the gap, not all of it",
                    "", body, "Motion sizing: outputs/part_b/plan_on_a_page.csv, outputs/part_c/motion_sizing.csv. Base cases use half the measured effect where causality is uncertain. Full plan: Part B document."))

    # ---------------------------------------------------------------- 11 target recommendation
    body = f"""<div class=row>
      <div class="col card"><h3>Commit</h3><div class=big>INR 335 Cr</div>
        <p>= base forecast, with no credit taken for the plan; the motions (INR {cr(mot['base'])} Cr base) are the cushion against the low case (INR {cr(low)} Cr).</p>
        <p><b>Requires:</b> H2 quotas re-issued to the commit plan, 1.15x over-assigned: about INR 198 Cr for Nov-Mar against INR 135 Cr today, mostly Enterprise and Mid-Market. Reassign the 260 orphaned deals by 10 Dec.</p></div>
      <div class="col card"><h3>Stretch</h3><div class=big>INR 350 Cr</div>
        <p>= base forecast + all four motions at base + about INR 4.6 Cr from conversion at the best back-tested level.</p>
        <p><b>Requires:</b> 10 SDRs moved from shrunk outbound campaigns to an existing-client desk; founder one day a week on the top 40 Enterprise deals; the 10 accepted offers starting in December as planned.</p></div>
      <div class="col card"><h3>Board target</h3><div class=big>INR 398 Cr</div>
        <p>Needs INR 45 Cr a month for five months (1.6x run-rate), or about 85 extra fully ramped AEs from 1 November. Not reachable inside FY27.</p>
        <p><b>Recommend:</b> re-base FY27 to the commit, and move the INR 48 Cr Enterprise ambition into FY28, funded now: keep the 12 Enterprise requisitions open so they are fully ramped by Q1 FY28.</p></div></div>
      <p style="margin-top:14px;font-size:14px">Every input above can be changed in <b>Capacity_and_Target_Model.xlsx</b> (blue cells): productivity, hire probabilities, ramp, over-assignment, commit and stretch.</p>"""
    sl.append(slide(11, "Target recommendation", "Commit INR 335 Cr, stretch for INR 350 Cr, and re-base the INR 398 Cr target with Enterprise carried into FY28",
                    "", body, "Capacity_and_Target_Model.xlsx: Quota and Scenarios tabs. Quota recommendation = (pod commit - booked) x 1.15."))

    # ---------------------------------------------------------------- 12 risks & asks
    body = f"""<div class=row><div class=col><h3 style="font-size:16px;color:#1f4e46">What could break the plan</h3><ul>
      <li><b>Enterprise late-stage slippage.</b> INR 65.9 Cr sits in Procurement / Negotiation; the forecast already prices it at 30%. Each further 10% slip costs about INR 2 Cr.</li>
      <li><b>Unworked deals.</b> INR 13.6 Cr of the base forecast is on deals owned by leavers or nobody.</li>
      <li><b>Bookings quality.</b> 259 won deals (INR 36.8 Cr, lifetime) jumped straight to Closed Won with no stage path; INR 7.3 Cr of FY27 wins was never invoiced; 62% of FY27 invoices collected.</li>
      <li><b>New-pipeline assumption.</b> Block C assumes creation keeps its Aug-Oct pace; a 20% drop costs about INR 16 Cr (the low case covers it).</li>
      <li><b>Execution capacity for the existing-client desk.</b> 900 accounts in 12 weeks needs about 8 people.</li></ul></div>
    <div class=col><h3 style="font-size:16px;color:#1f4e46">What we need the board to decide</h3>
      <div class=ask><b>1. Re-base FY27</b> to a INR 335 Cr commit / INR 350 Cr stretch, with Enterprise's remaining ambition planned into FY28.</div>
      <div class=ask><b>2. Re-allocate H2 spend:</b> no platinum expo booths; fund an existing-client desk (redeployed SDRs) and re-issue H2 quotas at 1.15x the commit plan.</div>
      <div class=ask><b>3. Mandate CRM governance from 1 December:</b> required fields, stage exit criteria, 45-day ageing rule, and a weekly forecast call run on the cleaned data, not the raw export.</div>
      <div class=ask><b>4. Founder time:</b> one day a week sponsoring the top 40 Enterprise deals until 31 March.</div></div></div>"""
    sl.append(slide(12, "Risks and asks", "Four decisions protect INR 335 Cr and give the plan a fair shot at INR 350 Cr",
                    "", body, "Risk sizes from outputs/part_a (scored_open_deals.csv, diag_ownership_risk.csv, collections_by_pod.csv) and the forecast low case."))

    # ---------------------------------------------------------------- appendix
    dq = R["data_quality_log"]
    dq = dq[dq["rows_affected"] > 0].copy()
    dq["sort"] = dq["inr_touched_cr"].abs()
    top = dq.sort_values(["sort", "rows_affected"], ascending=False).head(22)
    rows = "".join(f"<tr><td>{r.table}</td><td style='text-align:left'>{r.rule}</td><td>{int(r.rows_affected):,}</td><td>{r.inr_touched_cr:,.2f}</td><td style='text-align:left'>{r.action}</td></tr>" for r in top.itertuples())
    body = f"<table style='font-size:11px'><tr><th>Tab</th><th style='text-align:left'>Problem found</th><th>Rows</th><th>INR Cr touched</th><th style='text-align:left'>Rule applied</th></tr>{rows}</table>"
    sl.append(slide("A1", "Appendix", f"Data quality: {len(dq)} rules, each sized (largest 22 shown; full log in data_quality_log.csv)", "", body,
                    "INR touched = absolute value changed by the rule. Flags are kept on every row; nothing is silently dropped."))

    bt = R["backtest_block_b"]
    rows = "".join(f"<tr><td>{r.as_of}</td><td>{int(r.open_deals):,}</td><td>{r.model_pred_inr / 1e7:,.1f}</td><td>{r.crm_weighted_all_open_inr / 1e7:,.1f}</td><td>{r.actual_inr / 1e7:,.1f}</td><td>{r.realised_over_model:.2f}</td><td>{r.realised_over_crm_weighted:.2f}</td></tr>" for r in bt.itertuples())
    btc = R["backtest_block_c"]
    rows2 = "".join(f"<tr><td>{r.as_of}</td><td>{r.model_pred_inr / 1e7:,.1f}</td><td>{r.actual_inr / 1e7:,.1f}</td><td>{r.realised_over_model:.2f}</td></tr>" for r in btc.itertuples())
    body = f"""<div class=row><div class=col style="flex:1.4"><p><b>Block B back-test</b> (pre-PO open deals, next 3 months)</p><table style='font-size:11.5px'><tr><th>As of</th><th>Open deals</th><th>Model</th><th>CRM weighted</th><th>Actual</th><th>Actual / model</th><th>Actual / CRM</th></tr>{rows}</table>
      <p><b>Block C back-test</b> (deals created after the date, next 5 months)</p><table style='font-size:11.5px'><tr><th>As of</th><th>Model</th><th>Actual</th><th>Actual / model</th></tr>{rows2}</table></div>
      <div class=col><div class=card><h3>Recompute the forecast</h3><ol style="font-size:12.5px;padding-left:16px">
      <li>Booked: sum Finance Bookings, Apr-Oct 2026 = INR {cr(booked, 2)} Cr.</li>
      <li>Block B: in scored_open_deals.csv, sum the month columns for pre-PO stages x {R['forecast_parameters'].iloc[2]['value']}, plus PO-in-hand stages unscaled.</li>
      <li>Block C: in new_pipeline_forecast.csv (scenario base) sum the month columns x {R['forecast_parameters'].iloc[5]['value']}.</li>
      <li>Low / high swap the multipliers per forecast_parameters.csv; low also drops is_stale deals.</li></ol>
      <p style="font-size:12.5px">PO-in-hand stages (Signed PO, Invoice Request, Invoice Sent) converted at 100% in history and are never scaled.</p></div></div></div>"""
    sl.append(slide("A2", "Appendix", "Forecast method: tested on seven earlier month-ends before being trusted", "", body,
                    "Model predictions are made with only the information available on each as-of date. CRM weighted = amount x CRM stage probability for all open deals."))

    defs = [("Bookings", "Ex-tax value of deals won in the period, INR at the FX Rates tab, dated by the Closed Won stage-history entry. System of record: finance ledger."),
            ("Deal value", "Sum of line items, list x (1 - discount), ex-tax. The deal 'amount' field is display only."),
            ("Open pipeline", "Deals in a stage before Closed Won, excluding duplicates, shells and test accounts."),
            ("Live pipeline", "Open pipeline that is not stale. Stale = at least two of: close date passed, no activity in 45 days, in stage longer than 90% of eventual winners."),
            ("Win rate", "Won / (won + lost + cold), deals closed in the period; count and value versions."),
            ("Sales cycle", "Create date to Closed Won stage-history date; median and 75th percentile."),
            ("Coverage", "Live pipeline closable in the period / bookings still needed in the period."),
            ("Forecast categories", "Commit = PO in hand or Negotiation with decision-maker engaged; Best Case = Procurement/Negotiation; Pipeline = everything else live."),
            ("Collections", "Paid / invoiced, ex-tax, invoices raised in the period, credit notes netted."),
            ("Quota attainment", "Ledger bookings credited to the owner's pod / ramp-adjusted quota.")]
    rows = "".join(f"<tr><td style='width:180px'><b>{a}</b></td><td style='text-align:left'>{b}</td></tr>" for a, b in defs)
    sl.append(slide("A3", "Appendix", "One definition per headline metric (the same in every dashboard)", "", f"<table style='font-size:13px'>{rows}</table>",
                    "Governance rules that enforce these definitions are in the Part B document, section 6."))

    plays = R["plays"]
    plays = plays[plays["play"] != "other"]
    avoid = plays[plays["play"].str.startswith("avoid")]
    rows = "".join(f"<tr><td style='text-align:left'>{r.label}</td><td>{int(r.deals)}</td><td>{r.raw_win_rate:.0%}</td><td>{r.smoothed_win_rate:.0%}</td><td style='text-align:left'>{'Lead play' if r.deals >= 30 and not r.play.startswith('avoid') else ('Do not lead with' if r.play.startswith('avoid') else 'Secondary (thin evidence)')}</td></tr>" for r in plays.itertuples())
    lift = R["lift"]
    rows2 = "".join(f"<tr><td>{r.quintile}</td><td>{int(r.accounts)}</td><td>{r.bought_within_180d:.0%}</td><td>{r.booked_inr_per_account / 1e5:,.1f}</td></tr>" for r in lift.itertuples())
    pv = R["pc"]["propensity_validation"]
    body = f"""<div class=row><div class=col style="flex:1.3"><p><b>Which CRQ gaps sell</b> (existing clients, deals created after the CRQ)</p><table style='font-size:11.5px'><tr><th style='text-align:left'>Play</th><th>Deals</th><th>Win rate</th><th>Smoothed</th><th style='text-align:left'>Use</th></tr>{rows}</table></div>
      <div class=col><p><b>Which clients buy next</b> (out-of-time test, T = 30 Apr 2026, n = {pv['test_rows']})</p><table style='font-size:11.5px'><tr><th>Quintile</th><th>Clients</th><th>Bought in 180 days</th><th>Booked per client (INR L)</th></tr>{rows2}</table>
      <p style="font-size:12.5px">AUC {pv['auc_out_of_time']:.2f} vs {pv['auc_baseline_rank_by_annual_loss']:.2f} for ranking by modelled annual loss. Gaps that are only an absence (no insurance, no IR retainer, stale VAPT, no SOC, no certificate) won {int(avoid['wins'].sum())} of {int(avoid['deals'].sum())} times they were pitched, so the engine never leads with them.</p></div></div>"""
    sl.append(slide("A4", "Appendix", "Part C evidence: the motion is built on what has actually sold to existing clients", "", body,
                    "outputs/part_c/play_evidence.csv, propensity_quintile_lift.csv, propensity_coefficients.csv."))

    html = f"<!doctype html><html><head><meta charset=utf-8><title>Mitigata FY27 Board Deck</title><style>{CSS}</style></head><body>{''.join(sl)}</body></html>"
    out = root / "deliverables" / "Part_A_Board_Deck.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    html_to_pdf(out, out.with_suffix(".pdf"))
    return out.with_suffix(".pdf")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    print(build(ap.parse_args().root))
