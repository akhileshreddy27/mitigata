"""Part B (GTM plan + execution guides) and Part C (executed motion rationale) documents.

    python -m mitigata.report.docs --root .   -> deliverables/Part_B_GTM_Plan.pdf, deliverables/Part_C_Executed_Motion.pdf
"""
from __future__ import annotations

import argparse
import json
import math
import re
from pathlib import Path

import pandas as pd

from . import charts as CH
from .pdf import html_to_pdf

CSS = """
@page { size: A4; margin: 16mm 15mm 16mm 15mm; }
* { box-sizing: border-box; }
body { font-family: Arial, Helvetica, sans-serif; color: #0b0b0b; font-size: 10.5pt; line-height: 1.42; }
h1 { font-size: 22pt; margin: 0 0 4px; color: #0f2e28; }
h2 { font-size: 15pt; color: #1f4e46; border-bottom: 2px solid #1f4e46; padding-bottom: 3px; margin: 22px 0 8px; page-break-after: avoid; }
h3 { font-size: 12pt; color: #0f2e28; margin: 14px 0 4px; page-break-after: avoid; }
h4 { font-size: 10.5pt; margin: 10px 0 3px; color: #1f4e46; page-break-after: avoid; }
p { margin: 4px 0 7px; }
ul, ol { margin: 3px 0 8px; padding-left: 18px; }
li { margin-bottom: 2px; }
table { border-collapse: collapse; width: 100%; font-size: 9pt; margin: 6px 0 10px; page-break-inside: auto; }
tr { page-break-inside: avoid; }
th { background: #1f4e46; color: #fff; text-align: left; padding: 4px 5px; font-weight: bold; vertical-align: bottom; }
td { padding: 4px 5px; border-bottom: 1px solid #e3e2de; vertical-align: top; }
td.n, th.n { text-align: right; }
tr.tot td { font-weight: bold; border-top: 2px solid #1f4e46; }
.lead { font-size: 11.5pt; color: #2f2e2b; }
.box { border: 1px solid #d9e6e2; background: #f4f8f6; border-radius: 6px; padding: 8px 12px; margin: 8px 0; page-break-inside: avoid; }
.warn { border-color: #f1d3c4; background: #fdf6f2; }
.script { font-family: Consolas, 'Courier New', monospace; font-size: 8.6pt; white-space: pre-wrap; background: #f7f7f5; border: 1px solid #e3e2de; padding: 8px; border-radius: 4px; page-break-inside: avoid; }
.muted { color: #52514e; }
.small { font-size: 8.8pt; }
.cover { border-left: 6px solid #1f4e46; padding-left: 14px; margin-bottom: 14px; }
.pb { page-break-before: always; }
code { font-family: Consolas, monospace; font-size: 9pt; background: #f1f1ee; padding: 0 3px; border-radius: 3px; }
svg { max-width: 100%; height: auto; }
"""


def cr(v, d=1):
    return f"{v:,.{d}f}"


def tbl(df: pd.DataFrame, num_cols=(), fmt=None, cls_last_total=False) -> str:
    fmt = fmt or {}
    h = "".join(f"<th class={'n' if c in num_cols else ''}>{c}</th>" for c in df.columns)
    rows = []
    for i, r in enumerate(df.itertuples(index=False)):
        tds = []
        for c, v in zip(df.columns, r):
            if c in fmt and pd.notna(v) and v != "":
                v = fmt[c](v)
            tds.append(f"<td class={'n' if c in num_cols else ''}>{'' if (isinstance(v, float) and pd.isna(v)) else v}</td>")
        cls = " class=tot" if cls_last_total and i == len(df) - 1 else ""
        rows.append(f"<tr{cls}>{''.join(tds)}</tr>")
    return f"<table><tr>{h}</tr>{''.join(rows)}</table>"


def esc(s: str) -> str:
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


ARCH_SVG = """
<svg viewBox="0 0 980 455" xmlns="http://www.w3.org/2000/svg" font-family="Arial" font-size="12">
<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#52514e"/></marker></defs>
<rect x="10" y="10" width="610" height="400" rx="10" fill="#eef4fb" stroke="#9cbfe8"/>
<text x="22" y="32" font-weight="bold" fill="#1f4e80">DETERMINISTIC (Python, pandas, scikit-learn) - free, auditable, reruns on a fresh export</text>
<rect x="650" y="10" width="320" height="400" rx="10" fill="#fdf3ec" stroke="#f0b48f"/>
<text x="662" y="32" font-weight="bold" fill="#a2461a">LLM (optional, --llm) - wording only</text>
<g fill="#fff" stroke="#8a8984">
<rect x="30" y="50" width="170" height="58" rx="6"/><rect x="230" y="50" width="170" height="58" rx="6"/><rect x="430" y="50" width="170" height="58" rx="6"/>
<rect x="30" y="150" width="170" height="70" rx="6"/><rect x="230" y="150" width="170" height="70" rx="6"/><rect x="430" y="150" width="170" height="70" rx="6"/>
<rect x="30" y="270" width="170" height="70" rx="6"/><rect x="230" y="270" width="170" height="70" rx="6"/><rect x="430" y="270" width="170" height="70" rx="6"/>
<rect x="680" y="150" width="270" height="70" rx="6"/><rect x="680" y="270" width="270" height="70" rx="6"/>
</g>
<g fill="#0b0b0b">
<text x="42" y="74" font-weight="bold">1. Raw CRM export</text><text x="42" y="92">24 tabs, .xlsx</text>
<text x="242" y="74" font-weight="bold">2. clean.py</text><text x="242" y="92">55 rules, DQ log, INR</text>
<text x="442" y="74" font-weight="bold">3. Play evidence</text><text x="442" y="92">win rate per CRQ play</text>
<text x="42" y="174" font-weight="bold">4. Ranking validation</text><text x="42" y="192">random / rule / play / ML,</text><text x="42" y="208">leakage checks; rule wins</text>
<text x="242" y="174" font-weight="bold">5. Score + route</text><text x="242" y="192">lead play, SKU, value,</text><text x="242" y="208">owner, queue, holdout</text>
<text x="442" y="174" font-weight="bold">6. Template engine</text><text x="442" y="192">call script + 3 LinkedIn</text><text x="442" y="208">messages from facts</text>
<text x="42" y="294" font-weight="bold">9. Sizing + scorecard</text><text x="42" y="312">desk FTE, funnel, timing,</text><text x="42" y="328">holdout MDE, scorecard</text>
<text x="242" y="294" font-weight="bold">8. Validators</text><text x="242" y="312">300 chars, no email, no</text><text x="242" y="328">new numbers, no blanks</text>
<text x="442" y="294" font-weight="bold">7. Call-note signals</text><text x="442" y="312">phrase dictionary</text><text x="442" y="328">(budget, authority, timing)</text>
<text x="692" y="174" font-weight="bold">Tone rewrite (claude-opus-5-5, effort low)</text><text x="692" y="192">JSON schema output; gets only the template</text><text x="692" y="208">text; rejected if any rule in step 8 fails</text>
<text x="692" y="294" font-weight="bold">Unmatched call notes (future)</text><text x="692" y="312">extract budget / authority / timeline</text><text x="692" y="328">where the phrase dictionary finds nothing</text>
</g>
<g stroke="#52514e" stroke-width="1.6" fill="none" marker-end="url(#a)">
<line x1="200" y1="79" x2="228" y2="79"/><line x1="400" y1="79" x2="428" y2="79"/>
<path d="M515 108 L515 130 L115 130 L115 148"/><line x1="200" y1="185" x2="228" y2="185"/><line x1="400" y1="185" x2="428" y2="185"/>
<line x1="600" y1="185" x2="678" y2="185"/><path d="M515 220 L515 268"/><line x1="428" y1="305" x2="402" y2="305"/>
<line x1="228" y1="305" x2="202" y2="305"/><path d="M815 220 L815 245 L330 245 L330 268"/><line x1="678" y1="305" x2="602" y2="305"/>
</g>
<text x="10" y="434" fill="#52514e">Outputs: target_list.csv (1,528 queued, 4 waves, holdout), outreach/*.md (top 20), validation_*.csv, motion_sizing.csv, weekly_scorecard.csv</text>
<text x="10" y="452" fill="#52514e">Runtime about 50 s on a laptop; INR 0 without --llm; with it, an estimated USD 0.55 per 20 accounts (USD 0.01 on claude-haiku-5-5). LLM step implemented, not executed.</text>
</svg>"""


def load(root: Path) -> dict:
    A, B, Cc = root / "outputs" / "part_a", root / "outputs" / "part_b", root / "outputs" / "part_c"
    r = {"head": json.loads((A / "headline.json").read_text()), "pc": json.loads((Cc / "run_summary.json").read_text())}
    for k in ["forecast_summary", "diag_channel_economics", "diag_speed_to_lead", "diag_campaign_roi", "diag_discount_vs_win", "data_quality_log"]:
        r[k] = pd.read_csv(A / f"{k}.csv")
    for k in ["plan_on_a_page", "target_list_existing_clients", "target_list_linkedin_new_logos", "target_list_outbound_calling_new_logos",
              "enterprise_deal_desk_top40", "orphan_deals_to_reassign"]:
        r[k] = pd.read_csv(B / f"{k}.csv")
    for k in ["motion_sizing", "motion_monthly_by_pod", "play_evidence", "propensity_coefficients", "note_signal_validation",
              "weekly_scorecard", "outreach_assets", "validation_comparison", "validation_quintiles", "validation_leakage",
              "validation_calibration", "desk_fte_scenarios", "desk_workload", "holdout_design"]:
        r[k] = pd.read_csv(Cc / f"{k}.csv")
    r["reconciliation_forecast_plan_stretch"] = pd.read_csv(A / "reconciliation_forecast_plan_stretch.csv")
    r["overlap"] = pd.read_csv(B / "overlap_checks_existing_client_motion.csv")
    r["funnel_m2"] = pd.read_csv(B / "funnel_m2_linkedin.csv")
    r["funnel_m3"] = pd.read_csv(B / "funnel_m3_enterprise_desk.csv")
    r["funnel_m4"] = pd.read_csv(B / "funnel_m4_outbound_lists.csv")
    r["sample_asset"] = sorted((Cc / "outreach").glob("01_*.md"))[0].read_text(encoding="utf-8")
    return r


def capacity_summary(root: Path) -> pd.DataFrame:
    from openpyxl import load_workbook
    wb = load_workbook(root / "outputs" / "Capacity_and_Target_Model.xlsx", data_only=True)
    q, p = wb["Quota"], wb["Pipeline_Math"]
    rows = []
    for i in range(4, 10):
        rows.append({"Pod": q.cell(row=i, column=1).value,
                     "Still to book for target": q.cell(row=i, column=2).value,
                     "H2 quota today": q.cell(row=i, column=3).value,
                     "Pod commit (plan)": q.cell(row=i, column=5).value,
                     "Recommended H2 quota": q.cell(row=i, column=7).value,
                     "Live pipeline FY27": p.cell(row=i, column=5).value,
                     "Coverage of target": p.cell(row=i, column=6).value})
    return pd.DataFrame(rows)


# =====================================================================================  shared pieces
def wilson_low(p: float, n: int, z: float = 1.96) -> float:
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    return (c - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / d


def stage_control_table() -> str:
    return """<table><tr><th>Playbook stage (CRM stage)</th><th>Exit criteria</th><th>Required CRM evidence</th><th>Owner</th></tr>
    <tr><td><b>Target</b> (not yet in CRM)</td><td>Account and signal validated: on the ranked list, not in holdout, no open deal on the lead SKU</td><td>Account score, trigger signal, lead SKU, wave</td><td>Desk / SDR</td></tr>
    <tr><td><b>Contacted</b> (Lead)</td><td>A real two-way interaction: call connected or LinkedIn reply</td><td>Channel, date, outcome, contact</td><td>Desk / SDR</td></tr>
    <tr><td><b>Discovery</b> (Meeting Fixed -> Demo &amp; Requirements)</td><td>Meeting held; customer confirms the problem in their own words</td><td>Pain point, persona, trigger date, meeting notes</td><td>AE</td></tr>
    <tr><td><b>Qualified</b> (Questionnaire -> Scoping)</td><td>Commercial opportunity validated: decision-maker named, budget status known, dated trigger</td><td>Deal value from line items, decision-maker contact, budget status, timeline</td><td>AE</td></tr>
    <tr><td><b>Proposal</b> (Scoping -> Procurement)</td><td>Proposal presented and next step agreed with a date</td><td>Line items (SKU, amount), proposal file, next-step date</td><td>AE</td></tr>
    <tr><td><b>Negotiation</b> (Negotiation)</td><td>Commercial terms under discussion, decision date set</td><td>Discount approval reference if over 10%, decision date</td><td>AE + pod manager</td></tr>
    <tr><td><b>Closed Won</b> (Signed PO -> Invoice Sent -> Closed Won)</td><td>Booking evidence available and matching finance</td><td>PO number and file, invoice ID, booking date, amount = line items</td><td>AE + Finance</td></tr>
    <tr><td><b>Disqualify</b> (Closed Lost)</td><td>No problem we solve, no budget this FY and next, or the decision-maker says no</td><td>Lost reason (picklist), competitor if any</td><td>AE</td></tr>
    <tr><td><b>Nurture</b> (Cold, with a recall date)</td><td>Real need but trigger is 6+ months out, or no response after the full cadence</td><td>Recall date, reason, trigger to watch (renewal month, audit date)</td><td>SDR / AE</td></tr></table>"""


QUALIFICATION = """<table><tr><th>Area</th><th>Question</th><th>What a good answer looks like</th></tr>
<tr><td>Business problem</td><td>"What made this a priority now?"</td><td>A named event: audit finding, customer questionnaire, incident, renewal quote</td></tr>
<tr><td>Urgency</td><td>"What happens on what date if nothing changes?"</td><td>A date inside this financial year</td></tr>
<tr><td>Decision-maker</td><td>"Who signs this off, and can they join the next call?"</td><td>A named person who agrees to attend</td></tr>
<tr><td>Budget ownership</td><td>"Is there a budget line for this, and whose is it?"</td><td>Approved or earmarked, with an owner</td></tr>
<tr><td>Purchase timeline</td><td>"When do you need it in place, and when does the PO need to go out?"</td><td>Dates that work back from the trigger</td></tr>
<tr><td>Buying process</td><td>"How many quotes and how long does vendor onboarding take?"</td><td>Steps and lead time known (onboarding friction alone wins 15%: plan early)</td></tr>
<tr><td>Existing alternatives</td><td>"Who does this today, in-house or a provider? When does that contract end?"</td><td>Incumbent and end date, or a gap they admit</td></tr>
<tr><td>Commercial readiness</td><td>"If the scope fits, what would stop you signing this quarter?"</td><td>No blocker, or a blocker we can remove</td></tr></table>"""

OBJECTIONS = """<table><tr><th>Offering</th><th>Objection</th><th>Response (no promises we cannot keep)</th></tr>
<tr><td>Cyber insurance</td><td>"Our premium is already high."</td><td>"I can't promise a lower premium; what I can do is take your CRQ controls to our insurer panel and show you the terms the market offers, including an excess layer, before you decide."</td></tr>
<tr><td>Cyber insurance</td><td>"We'll look at it at renewal."</td><td>"Underwriters usually need several weeks. Starting now means you see terms before the renewal date rather than after."</td></tr>
<tr><td>Security services</td><td>"Our IT team handles security."</td><td>"That's common. We'd scope it to the gaps your CRQ shows and work alongside your team; you decide what stays in-house."</td></tr>
<tr><td>Security services</td><td>"We did a pentest last year."</td><td>"Then the question is what has changed since: new apps, cloud or vendors. A scoped retest of those is smaller than a full one."</td></tr>
<tr><td>Compliance</td><td>"The audit isn't until next year."</td><td>"A gap assessment now tells you how much work there is while there's time to do it; remediation can sit in next year's budget."</td></tr>
<tr><td>Compliance</td><td>"We'll use a template."</td><td>"Templates help with policy. Auditors ask for evidence that controls run; that's the part we help you collect."</td></tr>
<tr><td>Consultancy / vCISO</td><td>"We can't justify a retainer."</td><td>"We can start with a fixed-scope piece, for example a roadmap from your CRQ, and you decide on anything ongoing after you've seen it."</td></tr>
<tr><td>Any</td><td>"Send me a proposal."</td><td>"Happy to. To make it accurate I need 20 minutes with whoever signs off; can we book that first?"</td></tr></table>"""


# =====================================================================================  PART B
def part_b(root: Path, R: dict) -> str:
    H = R["head"]
    fs = R["forecast_summary"]
    base = fs[fs.scenario == "base"]["fy27_landing"].sum() / 1e7
    plan = R["plan_on_a_page"]
    mot = plan["base_cr"].sum()
    ms = R["motion_sizing"].set_index("scenario")
    mb = ms.loc["base"]
    mm = R["motion_monthly_by_pod"]
    mmb = mm.pivot_table(index="pod", columns="month", values="inr", aggfunc="sum", sort=False) / 1e7
    ec, li, ob = R["target_list_existing_clients"], R["target_list_linkedin_new_logos"], R["target_list_outbound_calling_new_logos"]
    sig = R["note_signal_validation"].set_index("signal")
    lf = H["linkedin_facts"]
    cap = capacity_summary(root)
    CV = H["capacity_views"]
    pc = R["pc"]
    vc = R["validation_comparison"]
    ce = R["diag_channel_economics"].set_index("channel")
    ec_wr, ec_n = float(ce.at["Existing Client", "win_rate"]), int(ce.at["Existing Client", "closed_n"])
    pop_wr = float(R["play_evidence"]["population_win_rate"].iloc[0])
    hd = R["holdout_design"]
    s = []

    s.append(f"""<div class=cover><h1>FY27 H2 Go-to-Market Plan and Execution Guides</h1>
    <p class=lead>Mitigata Founder's Office | CRM and finance extract as of 31 October 2026 | Plan period 2 November 2026 to 31 March 2027 | Revised edition</p></div>
    <div class=box><b>How to use this document.</b> Section 1 is the plan on one page and how it reconciles to the forecast. Section 2 ties the target to people and quota
    (the model is <code>outputs/Capacity_and_Target_Model.xlsx</code>). Section 3 covers each motion with its funnel. Section 4 covers the target lists and how the ranking was validated. Section 5 is the measurement design.
    Section 6 has the playbooks, section 7 governance, and section 8 the 30/60/90-day calendar. Labels used throughout: <b>Actual</b> = from the data;
    <b>Forecast</b> = modelled from the data; <b>Assumption</b> = a judgement, stated and editable.</div>""")

    # 1 ----------------------------------------------------------------------------------------------
    rec = R["reconciliation_forecast_plan_stretch"]
    ST = H["stretch"]
    rows = plan.assign(**{"FY27 base (INR Cr)": plan["base_cr"].map(lambda v: cr(v, 2)),
                          "Range": [f"{cr(a)} to {cr(b)}" for a, b in zip(plan["low_cr"], plan["high_cr"])]})
    rows = rows[["motion", "channel", "FY27 base (INR Cr)", "Range", "confidence", "owner", "note"]]
    rows.columns = ["Motion", "Channel", "FY27 base (INR Cr)", "Range", "Confidence", "Owner", "How it is sized"]
    s.append(f"""<h2>1. The plan on one page</h2>
    <p><b>Where we start (Actual + Forecast).</b> INR {cr(H['booked_ytd_finance_cr'])} Cr is booked (ledger, April to October). The base forecast is <b>INR {cr(base)} Cr</b>
    (scenario range {cr(H['forecast_cr']['low'])} to {cr(H['forecast_cr']['high'])}), INR {cr(398 - base)} Cr short of the INR 398 Cr board target. The shortfall sits in Enterprise.</p>
    <p><b>What the plan adds (Forecast, incremental).</b> Four motions add <b>INR {cr(mot, 2)} Cr</b> in the base case, taking FY27 to <b>INR {cr(H['plan_adjusted_cr'])} Cr</b>.
    We <b>commit INR {H['commit_cr']:.0f} Cr</b> and stretch for INR 350 Cr (rule and evidence below).</p>
    {tbl(rec.assign(inr_cr=rec['inr_cr'].map(lambda v: cr(v, 2))).rename(columns={'line': 'From forecast to stretch', 'inr_cr': 'INR Cr', 'type': 'Type'}))}
    <div class=box><b>Why the motions do not double count the forecast.</b>
    <ul><li><b>M1</b> never opens a SKU the client already has an open deal for; those deals are in block B. Block C (new deals) already expects existing-client purchases at the historical rate, so M1 takes a 25% incrementality haircut. <b>The 25% is a judgment</b>, not a measured value; the data only brackets it.
    The data brackets it: clients bought the <i>same</i> lead SKU organically within 180 days {R['overlap'].iloc[0]['rate']:.1%} of the time, and anything in the same pillar {R['overlap'].iloc[1]['rate']:.1%} of the time, against {R['motion_sizing'].set_index('scenario').loc['base','expected_wins'] / R['motion_sizing'].set_index('scenario').loc['base','accounts_worked']:.1%} expected wins per account worked. That puts true overlap between roughly {R['overlap'].iloc[0]['rate'] / (R['motion_sizing'].set_index('scenario').loc['base','expected_wins'] / R['motion_sizing'].set_index('scenario').loc['base','accounts_worked']):.0%} and {R['overlap'].iloc[1]['rate'] / (R['motion_sizing'].set_index('scenario').loc['base','expected_wins'] / R['motion_sizing'].set_index('scenario').loc['base','accounts_worked']):.0%}, so 25% is a middle judgment. The holdout (section 5) replaces it with a measured lift by January.</li>
    <li><b>M2</b> counts only extra conversions above today's conversion rate, which block C already embeds, and only half of that gap.</li>
    <li><b>M3</b> lifts the win probability of deals that are already in block B. It is applied in the model's probability space with the same back-test calibration ({ST['pre_po_multiplier_base']:.3f}), so the forecast's share of those deals is not counted twice.</li>
    <li><b>M4</b> is an <b>assumed contribution</b> (INR -0.5 to +1.5 Cr), a judgment rather than a measured effect; it is labelled "Assumed incremental" in the reconciliation.</li></ul></div>
    <p><b>The stretch's last INR {ST['stretch_gap_cr']:.1f} Cr</b> needs open pre-PO pipeline to convert at {ST['pre_po_multiplier_needed']:.3f} of the model instead of the average {ST['pre_po_multiplier_base']:.3f}. That happened in {ST['backtests_at_or_above']} of {ST['backtests']} back-tested months.
    It also needs every motion at base, December starters on time, and productivity above anything seen so far (section 2).</p>
    <p><b>Commit rule.</b> Capacity view with today's productivity trend (INR {CV['landing_capacity_trend_cr']:.1f} Cr) + motions at their low case (INR {plan['low_cr'].sum():.1f} Cr), rounded down to the nearest 5 = <b>INR {H['commit_cr']:.0f} Cr</b>.</p>
    {tbl(rows)}
    <h4>What we stop or shrink, and why</h4>
    <ul><li><b>Platinum expo booths.</b> FinSec Expo 2026 cost INR 1.44 Cr and has returned INR 0.03 Cr; Gulf Security Summit cost INR 0.93 Cr for INR 0.09 Cr. The CISO roundtable (INR 0.20 Cr spend, INR 9.7 Cr won) stays.</li>
    <li><b>Half of Manufacturing and GCC/US outbound calling.</b> Win rates of 11% and 10% against 18-20% for BFSI and SaaS. The freed SDR hours staff the 4-person existing-client desk.</li>
    <li><b>Cold-calling existing clients from outbound lists.</b> The same clients win 18% when an SDR cold-calls them and 59% when their account team runs the conversation.</li>
    <li><b>Discounts above 10% without approval.</b> Deals at 20%+ discount win 27.5% against 32.1% at none (n=915 vs 2,277).</li><li><b>Email.</b> Not part of any motion.</li></ul>""")

    # 2 ----------------------------------------------------------------------------------------------
    c = cap.copy()
    for col in c.columns[1:-1]:
        c[col] = c[col].map(lambda v: cr(v))
    c["Coverage of target"] = cap["Coverage of target"].map(lambda v: f"{v:.2f}x")
    fte = R["desk_fte_scenarios"]
    ftab = pd.DataFrame({"Scenario": fte["label"], "Desk FTE": fte["fte"].astype(int), "Accounts worked": fte["accounts_worked"].round(0).astype(int),
                         "Desk hours": fte["desk_hours"].round(0).astype(int), "Reached": fte["reached"].round(0).astype(int),
                         "Meetings": fte["meetings"].round(0).astype(int), "Opportunities": fte["opportunities"].round(0).astype(int),
                         "Last first touch": fte["last_first_touch"], "FY27 incremental (INR Cr)": (fte["fy27_incremental_inr"] / 1e7).map(lambda v: cr(v, 2)),
                         "Per FTE (INR Cr)": (fte["fy27_incremental_per_fte_inr"] / 1e7).map(lambda v: cr(v, 2))})
    wl = R["desk_workload"]
    s.append(f"""<h2 class=pb>2. Capacity and target model</h2>
    <p>The workbook ties the board target to reps, ramp, quota, pipeline coverage and conversion. Blue cells are inputs with their source noted; everything else is a formula.
    Tabs: <b>Inputs</b>, <b>Hiring</b> (44 requisitions weighted by status: offer accepted 90%, interviewing 50%, no candidates 15%, on hold 0%; ramp 0/25/50/75/100%), <b>Capacity</b>, <b>Pipeline_Math</b>, <b>Quota</b>, <b>Scenarios</b> and <b>Desk</b> (new).</p>
    {tbl(c, num_cols=list(c.columns[1:]), cls_last_total=True)}
    <h3>2.1 Capacity view vs pipeline view</h3>
    <table><tr><th>View of FY27</th><th class=n>INR Cr</th><th>What it measures</th></tr>
    <tr><td>Capacity, flat productivity</td><td class=n>{CV['landing_capacity_flat_cr']:.1f}</td><td>Ramped AE-months x each pod's Aug-Oct productivity, with attrition and status-weighted hires</td></tr>
    <tr><td>Capacity, productivity trend</td><td class=n>{CV['landing_capacity_trend_cr']:.1f}</td><td>Same, with productivity rising {CV['productivity_growth_per_month']:.1%} a month (13-month trend)</td></tr>
    <tr><td>Pipeline forecast, base</td><td class=n>{CV['landing_pipeline_cr']:.1f}</td><td>Actual open deals + yield of deals not yet created, back-tested</td></tr></table>
    <p>The two views answer different questions and are not forced to match. The pipeline view implies <b>INR {CV['implied_productivity_with_hires_l']:.1f} lakh per ramped AE-month</b> for November to March, against
    INR {CV['recent_productivity_l']:.1f} lakh in Aug-Oct and a best month of INR {CV['best_month_productivity_l']:.1f} lakh. So the forecast is operationally achievable only if the recent acceleration continues.
    Pipeline creation is up about 21-23% on the spring (appendix A5 of the deck) and new deals have been converting faster than modelled in every back-test, so that is plausible but not safe. Hence the commit at INR {H['commit_cr']:.0f} Cr.</p>
    <ul><li><b>Coverage.</b> Enterprise holds live pipeline of 0.57x what it still needs for target, against roughly 3.4x needed at its 30% value win rate.</li>
    <li><b>Quota.</b> H2 quotas total INR 135 Cr, 60% of what is left to book. Re-issued at 1.15x the plan they become about INR 198 Cr.</li>
    <li><b>The board target</b> would need about 85 more fully ramped AEs from 1 November (Scenarios tab). New hires add about INR 5 Cr this year; their value is FY28.</li></ul>
    <h3>2.2 Existing-client desk: bottom-up workload (Assumptions, editable on the Desk tab)</h3>
    {tbl(wl.rename(columns={'task': 'Desk task per account', 'minutes_per_account': 'Minutes'}), num_cols=['Minutes'])}
    <p>Productive hours per desk FTE = 40 h x (1 - 15% leave, holidays, training) x (1 - 25% internal meetings and admin) = <b>{pc['sizing_params']['productive_hours_per_fte_week']:.1f} h a week</b>,
    so one FTE works about {pc['sizing_params']['productive_hours_per_fte_week'] / pc['sizing_params']['desk_hours_per_account']:.0f} accounts a week (first two weeks at half pace).
    900 accounts in 12 weeks needs {pc['sizing_params']['required_fte_900_accounts_12_weeks']:.1f} FTE. Meetings (about 80 minutes each including prep and follow-up) are run by the account owner,
    {mb['ae_hours']:.0f} AE hours in total spread across {int(R['head'].get('active_aes', 123))} AEs. <b>The original plan's 8 people was more than double the need; the plan now uses 4.</b></p>
    <h3>2.3 Desk capacity scenarios (base funnel)</h3>
    {tbl(ftab, num_cols=list(ftab.columns[1:]))}
    <p>Bookings do not scale with headcount: there are {pc['clients_scored']:,} eligible CRQ clients, and 4 FTE already reach all of them by late February.
    Extra FTE only move first touches earlier, so more deals close before 31 March: +INR {(fte['fy27_incremental_inr'].iloc[1] - fte['fy27_incremental_inr'].iloc[0]) / 1e7:.1f} Cr for 4 more people, +INR {(fte['fy27_incremental_inr'].iloc[2] - fte['fy27_incremental_inr'].iloc[1]) / 1e7:.1f} Cr for 4 beyond that.
    Demand, not people, is the constraint.</p>""")

    # 3 ----------------------------------------------------------------------------------------------
    mo_rows = "".join(f"<tr><td>{p.replace(' Pod', '')}</td>" + "".join(f"<td class=n>{cr(v, 2)}</td>" for v in mmb.loc[p]) + f"<td class=n><b>{cr(mmb.loc[p].sum(), 2)}</b></td></tr>" for p in mmb.index)
    tot = mmb.sum()
    mo_rows += "<tr class=tot><td>Total</td>" + "".join(f"<td class=n>{cr(v, 2)}</td>" for v in tot) + f"<td class=n>{cr(tot.sum(), 2)}</td></tr>"
    f1 = pd.DataFrame([
        ("Accounts worked (rank order, holdout last)", mb["accounts_worked"], "Actual list; 4 FTE reach all by 22 Feb"),
        ("Reached (call connected or LinkedIn reply)", mb["reached"], "Assumption 60%; per-touch connect 43% (calls), reply 37% (LinkedIn) in activity data"),
        ("Meetings held", mb["meetings"], "Assumption 55% of reached"),
        ("Qualified opportunities", mb["opportunities"], "Assumption 70% of meetings"),
        ("Proposals (reach Scoping)", mb["proposals"], "Actual: 69% of existing-client deals reach Scoping"),
        ("Closed-won deals (eventual)", mb["expected_wins"], f"Actual play win rates x half the existing-client channel lift: average {mb['avg_win_rate']:.1%}"),
        ("Average booking value (INR lakh)", mb["avg_booking_value_inr"] / 1e5, "Actual: median won value of the lead SKU in the client's segment"),
        ("Bookings, eventual (INR Cr)", mb["eventual_bookings_inr"] / 1e7, "wins x value, account by account"),
        ("Incremental, eventual (INR Cr)", mb["incremental_eventual_inr"] / 1e7, "x 75% incrementality (judgment; data brackets overlap at 2-47%)"),
        ("Incremental, closing by 31 Mar (INR Cr)", mb["fy27_incremental_inr"] / 1e7, f"x {mb['share_closing_by_31_mar']:.0%} timing from the 31-day existing-client cycle"),
    ], columns=["Stage", "Base", "Basis"])
    f1["Base"] = f1["Base"].map(lambda v: f"{v:,.1f}")
    check900 = 900 * 0.6 * 0.55 * 0.7
    f2 = R["funnel_m2"].assign(base=lambda t: t["base"].map(lambda v: f"{v:,.1f}"))
    f3 = R["funnel_m3"].assign(base=lambda t: t["base"].map(lambda v: f"{v:,.1f}"))
    f4 = R["funnel_m4"]
    f4t = pd.DataFrame({"List": f4["campaign"], "Closed deals": f4["closed_deals"], "Win rate": f4["win_rate"].map(lambda v: f"{v:.1%}"),
                        "Won (INR Cr)": (f4["won_inr"] / 1e7).map(lambda v: cr(v)), "Spend (INR Cr)": (f4["spend_inr"] / 1e7).map(lambda v: cr(v, 2)),
                        "Won per rupee": f4["won_per_rupee"].map(lambda v: f"{v:.1f}"), "Plan": f4["plan"]})
    s.append(f"""<h2 class=pb>3. Motion design and funnel economics</h2>
    <h3>M1. Existing clients: CRQ-triggered cross-sell (lead motion)</h3>
    <p><b>Segment and persona.</b> The {pc['clients_scored']:,} clients with a CRQ on file, worked in rank order from 2 November by a 4-person desk that books meetings for the account owner. Persona follows the lead SKU:
    CFO / Finance Controller / Head of Risk for insurance; Compliance Manager / Head of Risk / CISO for compliance; CISO / Head of Information Security for security.
    <b>Lead SKUs</b>: D&amp;O and GPA where the client already buys insurance from us; a cyber excess layer where the sum insured is below the CRQ's modelled loss; the named regulator's framework (DPDPA, RBI, SEBI, IRDAI, PCI DSS, GDPR, SOC 2); ransomware recovery and Gordon AI risk quantification where the client already buys security.</p>
    <p><b>Why the data supports it.</b> Existing-client deals win {ec_wr:.0%} (n={ec_n}) with a 31-day median cycle, on 0.7% of programme spend. The plays that win were measured: under-insurance 51% (n=35), regulator mandate 45% (n=133), expansion inside an owned pillar 41% (n=284). Gaps that are only an absence won 3 of 140 times and are never the lead.</p>
    {tbl(f1, num_cols=['Base'])}
    <p class=small>Check against the 900-account example: 900 x 60% x 55% x 70% = {check900:.0f} opportunities, which matches the model's rate (0.231 opportunities per account worked). The plan now works all {pc['clients_scored']:,} eligible clients, not 900.</p>
    <p><b>Expected incremental bookings by month (INR Cr, base):</b></p>
    <table><tr><th>Owner pod</th>{''.join(f'<th class=n>{m}</th>' for m in mmb.columns)}<th class=n>FY27</th></tr>{mo_rows}</table>

    <h3>M2. LinkedIn: 60-minute speed-to-lead SLA and junk filter</h3>
    <p><b>Segment and persona.</b> Inbound LinkedIn form fills from India, UAE, Singapore, UK and USA from CISO, Head of Information Security, CIO, CTO, Compliance Manager or CFO, plus outbound LinkedIn to the ranked new-logo list. <b>Lead SKU:</b> what the prospect asked for; otherwise cyber insurance.
    <b>Why:</b> conversion falls from 73% when a lead is touched within 15 minutes to 22% after 4 hours (n=5,905 genuine leads). <b>Shrink:</b> generic CISO sponsored content (C11). <b>Keep:</b> LinkedIn Live sessions and founder posts.</p>
    {tbl(f2.rename(columns={'stage': 'Stage', 'base': 'Base', 'basis': 'Basis'}), num_cols=['Base'])}

    <h3>M3. Enterprise late-stage deal desk</h3>
    <p>The 40 largest live Enterprise deals in Procurement or Negotiation. The founder sponsors each deal, with a weekly 30-minute review and procurement / legal blockers escalated within 48 hours. 'Procurement or legal blocked' is 7% of losses, and Enterprise cycles run 118 days.</p>
    {tbl(f3.rename(columns={'stage': 'Stage', 'base': 'Base', 'basis': 'Basis'}), num_cols=['Base'])}

    <h3>M4. Outbound calling: refocus, don't grow</h3>
    <p>Regulated BFSI and SaaS / IT accounts in India that are not clients; CISO, Head of Information Security, IT Security Manager, Compliance Manager. Trigger lists first: past timing / budget losses over 90 days old and genuine LinkedIn leads that never converted.
    The workbook has no record of dials that did not become deals, so a dial-level funnel cannot be built from history; the list-level economics below are what the data supports. <b>The M4 number (INR -0.5 to +1.5 Cr) is an assumption.</b> The dial-to-meeting funnel is a KPI to start measuring (section 8).</p>
    {tbl(f4t, num_cols=['Closed deals', 'Win rate', 'Won (INR Cr)', 'Spend (INR Cr)', 'Won per rupee'])}

    <h3>Protect the base: reassign orphaned deals</h3>
    <p>{len(R['orphan_deals_to_reassign'])} open deals (INR {R['orphan_deals_to_reassign']['amount_inr'].sum() / 1e7:.1f} Cr) are owned by reps who left or by nobody; INR 13.6 Cr of the base forecast sits on them. Pod managers reassign every one by 13 November from <code>orphan_deals_to_reassign.csv</code>.</p>""")

    # 4 ----------------------------------------------------------------------------------------------
    def prev(df, cols, n=10):
        return tbl(df.head(n)[cols].rename(columns=lambda c: c.replace("_", " ")))
    ec_prev = ec[~ec["holdout"]].assign(value_lakh=(ec["lead_sku_typical_value_inr"] / 1e5).round(1), win=(ec["play_win_rate"] * 100).round(0).astype(int).astype(str) + "%")
    li_prev = li.assign(value_lakh=(li["typical_value_inr"] / 1e5).round(1))
    ob_prev = ob.assign(value_lakh=(ob["typical_value_inr"] / 1e5).round(1))
    nv = H["new_logo_list_validation"]
    vct = pd.DataFrame({"Ranking": vc["method"].str[3:], "AUC": vc["auc"].map(lambda v: f"{v:.3f}"),
                        "Precision top 10%": vc["precision_top_10"].map(lambda v: f"{v:.1%}"), "Precision top 20%": vc["precision_top_20"].map(lambda v: f"{v:.1%}"),
                        "Lift top 20%": vc["lift_top_20"].map(lambda v: f"{v:.2f}x"), "Recall top 20%": vc["recall_top_20"].map(lambda v: f"{v:.1%}"),
                        "Opps per 100, top 20%": vc["opportunities_per_100_top_20"].map(lambda v: f"{v:.0f}"),
                        "Pipeline / acct, top 20% (INR L)": (vc["pipeline_per_account_top_20"] / 1e5).map(lambda v: f"{v:.1f}"),
                        "Booked / acct, top 20% (INR L)": (vc["bookings_per_account_top_20"] / 1e5).map(lambda v: f"{v:.1f}")})
    q = R["validation_quintiles"]
    qt = pd.DataFrame({"Method": q["method"].str[3:], "Quintile": q["quintile"], "Clients": q["accounts"], "Bought in 180 days": q["bought_within_180d"].map(lambda v: f"{v:.1%}"),
                       "Opps per 100": q["opportunities_per_100"].map(lambda v: f"{v:.0f}"), "Pipeline / client (INR L)": (q["pipeline_per_account_inr"] / 1e5).map(lambda v: f"{v:.1f}"),
                       "Booked / client (INR L)": (q["bookings_per_account_inr"] / 1e5).map(lambda v: f"{v:.1f}")})
    lk = R["validation_leakage"]
    cal = R["validation_calibration"]
    s.append(f"""<h2 class=pb>4. Target company lists and how the ranking was validated</h2>
    <table><tr><th>File (outputs/part_b/)</th><th>Rows</th><th>Ranking logic</th><th>Validation</th></tr>
    <tr><td>target_list_existing_clients.csv</td><td class=n>{len(ec)}</td><td>Rule-based account score (0-7 points) x value of the best validated play; +25% when the cyber policy renews within 4 months. Columns give wave, first-touch week and holdout flag</td><td>Out of time, against random, play-based and ML ranking (below)</td></tr>
    <tr><td>target_list_linkedin_new_logos.csv</td><td class=n>{len(li)}</td><td>Win rate of the industry x segment cell on LinkedIn (smoothed) x median deal value; x1.5 for a recent genuine form fill, x1.2 for a past timing / budget loss</td><td>Cell rates from FY26 ranked FY27 deals: AUC {nv['LinkedIn']['auc_out_of_time']:.2f}. Weak, so the why-now signals drive the top of the list</td></tr>
    <tr><td>target_list_outbound_calling_new_logos.csv</td><td class=n>{len(ob)}</td><td>Same construction on outbound outcomes; Manufacturing and international excluded</td><td>AUC {nv['Outbound Calling']['auc_out_of_time']:.2f}; same caveat</td></tr></table>
    <h3>4.1 Existing clients: which ranking to use</h3>
    <p>Test set: every client with a CRQ on 30 April 2026 (n={pc['propensity_validation']['test_rows']}). Outcome: a new deal created after that date and won within 180 days (base rate {pc['propensity_validation']['test_base_rate']:.1%}).
    Random-order figures are expected values. Rule-based points: 2 for buying from two or more pillars, plus 1 each for an IR retainer, a cyber policy, Enterprise segment, more than 180 days as a client, and a CRQ score of 60 or more.</p>
    {tbl(vct, num_cols=list(vct.columns[1:]))}
    {tbl(qt, num_cols=['Clients', 'Bought in 180 days', 'Opps per 100', 'Pipeline / client (INR L)', 'Booked / client (INR L)'])}
    <h3>4.2 Leakage and calibration checks</h3>
    {tbl(lk.rename(columns={'check': 'Check', 'result': 'Result'}))}
    <p>Calibration by quintile (model predicted vs observed): {', '.join(f"{r.quintile} {r.mean_predicted:.0%} vs {r.observed:.0%}" for r in cal.itertuples())}. The model is reasonably calibrated in the upper quintiles and under-predicts the lowest.</p>
    <div class=box><b>Decision.</b> The model's 0.63 AUC was flattered by training labels that ran past the test date. Re-trained strictly, it scores about 0.57, the same as the hand rule, and the rule's top 20% books more per client (INR {vc.iloc[1]['bookings_per_account_top_20'] / 1e5:.1f} vs {vc.iloc[3]['bookings_per_account_top_20'] / 1e5:.1f} lakh) because it favours larger, multi-pillar clients.
    <b>The live list therefore ranks by the rule</b>, which a pod manager can apply by hand, and the model is kept as a challenger to re-test monthly as labelled outcomes accumulate. The play-based score is close to random at choosing <i>who</i> to call; it is used only to choose <i>what</i> to lead with.</div>
    <p><b>Business-level validation.</b> The historical data can show conversion, opportunities, pipeline and bookings per client by score band (tables above). It cannot show meetings per 100 accounts or outreach hours per opportunity, because the CRM logs activity only on deals that already exist.
    Those become <b>measurement KPIs</b>, captured from week 1: meetings per 100 accounts touched (base 33), opportunities per 100 (base 23), desk hours per opportunity (base {mb['desk_hours'] / mb['opportunities']:.1f}).</p>
    <h4>Existing clients: first 10 treatment accounts</h4>{prev(ec_prev, ['rank', 'wave', 'account_name', 'owner_name', 'lead_sku', 'trigger_signal', 'win', 'value_lakh'])}
    <h4>LinkedIn new logos: first 10 of {len(li)}</h4>{prev(li_prev, ['rank', 'account_name', 'industry', 'segment', 'route_to_pod', 'lead_sku', 'why_now', 'contact_title'])}
    <h4>Outbound calling new logos: first 10 of {len(ob)}</h4>{prev(ob_prev, ['rank', 'account_name', 'industry', 'segment', 'route_to_pod', 'lead_sku', 'why_now', 'contact_title'])}
    <p class=small>Contacts named in the files are for routing inside Mitigata's CRM only. No company or person in the workbook was contacted.</p>""")

    # 5 ----------------------------------------------------------------------------------------------
    hdt = pd.DataFrame({"Metric (84 days after first touch)": hd["metric"], "Role": hd["role"],
                        "Holdout rate (history)": hd["holdout_baseline_rate"].map(lambda v: f"{v:.1%}"),
                        "SE (pts)": hd["standard_error_pts"].map(lambda v: f"{v:.1f}"),
                        "Min. detectable lift (pts)": hd["minimum_detectable_lift_pts"].map(lambda v: f"{v:.1f}"),
                        "Expected lift (pts)": hd["expected_lift_pts"].map(lambda v: f"{v:.1f}"),
                        "Power": hd["power_for_expected_lift"].map(lambda v: f"{v:.0%}")})
    nt_, nc_ = int(hd["treatment_accounts"].iloc[0]), int(hd["holdout_accounts"].iloc[0])
    prim = hd.iloc[0]
    s.append(f"""<h2 class=pb>5. Measuring incrementality: wait-list holdout (proposed design, built into the list)</h2>
    <ul><li><b>Eligibility:</b> clients scheduled for first touch in Waves 1-2 (2 Nov - 25 Dec) with no open deal on the lead SKU: {nt_ + nc_} accounts.</li>
    <li><b>Randomisation:</b> within each owner pod, a seeded random 20% is drawn as holdout ({nc_} accounts; seed 27, reproducible). Holdout accounts move to the end of the queue: business as usual until late February, then worked. This wait-list design costs timing, not the accounts; the cost is already inside M1.</li>
    <li><b>Treatment:</b> the other {nt_} Wave 1-2 accounts get the full cadence.</li>
    <li><b>Measurement period:</b> 84 days from first touch (holdout measured over the same calendar window).</li>
    <li><b>Primary metric:</b> share of accounts opening a deal in the lead SKU's pillar. It is closest to what the motion does and has the lowest background rate, so it gives the most power. Secondary: any new deal; a won deal.</li></ul>
    {tbl(hdt, num_cols=['Holdout rate (history)', 'SE (pts)', 'Min. detectable lift (pts)', 'Expected lift (pts)', 'Power'])}
    <p class=small><b>How it is calculated.</b> Holdout rates are what clients actually did in 84 days after 28 Feb, 30 Apr and 30 Jun 2026 (pillar rate weighted by the eligible accounts' lead-SKU pillar mix).
    SE = sqrt(p(1 - p)(1/{nt_} + 1/{nc_})); minimum detectable lift = (1.96 + 0.84) x SE (5% two-sided, 80% power); power = Phi(expected lift / SE - 1.96).
    Expected lift = motion opportunity rate (60% x 55% x 70% = 23.1% of accounts) x (1 - holdout rate), because treated accounts that would have opened a deal anyway add nothing.
    An earlier draft quoted about 23 points of lift for 'any new deal'; that ignored this overlap, and the correct figure is {hd.iloc[1]['expected_lift_pts']:.0f} points.</p>
    <p><b>What the test can and cannot show.</b> The primary metric is well powered (minimum detectable lift {prim['minimum_detectable_lift_pts']:.1f} points against about {prim['expected_lift_pts']:.0f} expected), and stays detectable even in the low funnel case (13.5% opportunity rate x (1 - {prim['holdout_baseline_rate']:.1%}), about 12 points).
    Won deals are at the edge ({hd.iloc[2]['power_for_expected_lift']:.0%} power), and a bookings lift cannot be measured inside FY27. That is read in Q1 FY28, after holdout accounts are worked and both groups have closed.
    Holdout accounts can still arrive through partners or inbound, which dilutes the measured lift: the result is a conservative estimate. Assumes accounts respond independently; pods are balanced by stratification.</p>""")

    # 6 ----------------------------------------------------------------------------------------------
    dm = sig.loc["authority: decision_maker_engaged"]
    s.append(f"""<h2 class=pb>6. Sales playbooks</h2>
    <h3>6.1 Stage control table (all three playbooks)</h3>{stage_control_table()}
    <h3>6.2 Qualification questions</h3>{QUALIFICATION}
    <p>Evidence from reps' own call notes on closed deals: decision-maker on the call wins {dm['win_rate']:.0%} (n={int(dm['deals']):,}) vs {sig.loc['authority: unclear', 'win_rate']:.0%} when unclear;
    budget approved {sig.loc['budget: approved', 'win_rate']:.0%} vs {sig.loc['budget: not_approved', 'win_rate']:.0%} not approved; dated trigger {sig.loc['timeline: urgent', 'win_rate']:.0%} vs {sig.loc['timeline: vague', 'win_rate']:.0%} vague.</p>
    <h3>6.3 Objection handling by offering</h3>{OBJECTIONS}
    <div class=box><b>Discount guardrails.</b> AE up to 10%; pod manager 10-15%; deal desk (founder + finance) above 15%, only against a multi-year term, a second SKU or a reference.</div>
    <div class=box><b>Handoffs.</b> SDR -> AE when the first meeting is held and logged. AE -> delivery at Signed PO Received: a kickoff call within 5 working days, with the CRQ, line items and PO attached. The insurance desk joins insurance deals from Scoping. An existing client is never handed to an outbound SDR.</div>
    <h3>Playbook 1: Existing clients (account owner + existing-client desk)</h3>
    <p><b>Cadence (10 working days):</b> day 1 call + LinkedIn connection note; day 3 LinkedIn message 2; day 4 call; day 8 LinkedIn message 3; day 10 final call, then Nurture with a recall date. <b>Opening line:</b> "Hi [name], this is [owner] from Mitigata. We work with you on [what they buy]. I am calling about something specific in your CRQ. Do you have two minutes?"
    Scripts and LinkedIn sequences are generated per account by the Part C engine (<code>outputs/part_c/outreach/</code>). The script for the top treatment account:</p>
    <div class=script>{esc(re.search(r'```\n(.*?)```', R['sample_asset'], re.S).group(1))}</div>
    <h3>Playbook 2: LinkedIn inbound and outbound</h3>
    <p><b>Triage first:</b> student / job seeker / freelancer titles, job or internship requests, home-antivirus questions, vendor pitches and out-of-market countries are Disqualified, never routed. <b>SLA:</b> every genuine lead touched within 60 minutes in business hours (target 15); out-of-hours by 10:00 next working day; unassigned after 15 minutes escalates to the SDR lead.
    <b>Opening line:</b> "Hi [name], [SDR] from Mitigata. You asked about [their request] a few minutes ago. Two quick questions so the right specialist calls you back today."
    <b>LinkedIn sequence (outbound list):</b> day 0 connection note under 300 characters referencing their trigger; day 3 one insight tied to it (a circular, deadline or sector incident); day 8 a specific ask for 20 minutes; then Nurture after 30 days.</p>
    <h3>Playbook 3: Outbound calling (regulated BFSI and SaaS)</h3>
    <p><b>List order:</b> past timing / budget losses, then unconverted genuine form fills, then ICP fit. <b>Opening line:</b> "Hi [name], [SDR] from Mitigata. We help [BFSI / SaaS] teams get through [RBI / SEBI / SOC 2] audits with the evidence ready. Is your next audit date fixed?"
    <b>Script:</b> permission (60 seconds), trigger and date, two discovery questions (last audit finding; who owns remediation), offer a 20-minute scoping call with an AE, and book it on the call.
    <b>Cadence:</b> 3 calls and 2 LinkedIn touches over 8 working days. <b>Log every dial</b> (connect, no answer, wrong number) so the dial-to-meeting funnel can be measured.</p>""")

    # 7 ----------------------------------------------------------------------------------------------
    s.append(f"""<h2 class=pb>7. Governance and reporting system</h2>
    <h3>7.1 Rules that stop the problems we found, and how each is enforced</h3>
    <table><tr><th>Problem found (rows)</th><th>Rule</th><th>Enforcement</th><th>Owner</th></tr>
    <tr><td>Amounts in lakhs, extra zeros, GST, placeholders (490); blank amounts (311)</td><td>Deal amount = sum of line items, ex-tax, read-only</td><td>Validation rule blocks leaving Questionnaire without line items; amount field locked</td><td>RevOps</td></tr>
    <tr><td>Duplicate deals (75) and accounts (216)</td><td>One deal per account + SKU + value within 30 days; unique domain</td><td>Duplicate check on save; weekly duplicate report from the pipeline run</td><td>RevOps</td></tr>
    <tr><td>Text / blank / impossible close dates (536)</td><td>Date picker; open close date &gt;= today and &gt; create date</td><td>Validation rule; Monday report of close dates in the past</td><td>RevOps, AEs</td></tr>
    <tr><td>Won with no stage path (259)</td><td>Closed Won only from Invoice Sent; stage stamps system-only</td><td>Stage-path rule; field-level security on history</td><td>RevOps</td></tr>
    <tr><td>Leaver / no / non-AE owners (353)</td><td>Every open deal has an active AE owner</td><td>Leaver checklist reassigns; nightly ownership check alerts the pod manager</td><td>Pod managers</td></tr>
    <tr><td>Free-text lead source and lost reason</td><td>Picklists (7 channels, 9 reasons); reason mandatory on Lost / Cold</td><td>Required field at stage change</td><td>RevOps</td></tr>
    <tr><td>Forecast category typed freely</td><td>Category derived from stage + qualification fields</td><td>Formula field; reps can lower, not raise</td><td>RevOps</td></tr>
    <tr><td>No next step on live deals</td><td>Next-step date mandatory on every open deal, within 14 days</td><td>Required field; overdue next steps on the pod dashboard</td><td>AEs</td></tr>
    <tr><td>Stale deals (1,179)</td><td>21 days no activity: rep alert; 45: manager; 2 of 3 stale signals: out of forecast; 120: auto-Cold</td><td>Automated alerts from the Monday run</td><td>RevOps, pod managers</td></tr>
    <tr><td>Discounts that buy nothing</td><td>Approval above 10%</td><td>Approval workflow; Negotiation blocked without approval ID</td><td>Pod managers, founder</td></tr>
    <tr><td>Won but not invoiced (INR 7.3 Cr); duplicate invoices (39)</td><td>Booking evidence (PO + invoice ID) before Closed Won; unique invoice ID</td><td>Required files at stage change; daily exception report</td><td>Finance</td></tr>
    <tr><td>CRM vs ledger drift</td><td>Closed-won reconciles to the finance ledger every month within 0.5%</td><td><code>finance_reconciliation_pod_month.csv</code> reviewed at month close</td><td>Finance, RevOps</td></tr>
    <tr><td>Conflicting quota rows (63)</td><td>One quota per rep-month, loaded and locked by finance</td><td>Unique key on load</td><td>Finance</td></tr></table>
    <h3>7.2 Stage definitions and required fields</h3><p>As in the stage control table (6.1). The CRM enforces the 'Required CRM evidence' column as mandatory fields at each transition.</p>
    <h3>7.3 Forecast cadence and deadlines</h3>
    <table><tr><th>When</th><th>What</th><th>Who</th></tr>
    <tr><td>Monday 07:00</td><td><code>python run.py</code> on the overnight export: cleaned data, model forecast, stale / orphan / duplicate lists, motion scorecards, data-quality log</td><td>RevOps (scheduled)</td></tr>
    <tr><td>Monday 09:30 deadline</td><td>Reps submit close dates, next steps, qualification fields; submissions lock at 09:30</td><td>AEs</td></tr>
    <tr><td>Monday 11:00</td><td>Pod call: Commit deals, slips, exceptions (missing fields, overdue next steps, discount requests)</td><td>Pod manager</td></tr>
    <tr><td>Tuesday 10:00</td><td>Roll-up: pod calls vs model forecast; gaps above 10% explained deal by deal</td><td>Founder's Office</td></tr>
    <tr><td>Friday</td><td>Data-quality audit: rule pass rate, new duplicates, stale share, orphans</td><td>RevOps</td></tr>
    <tr><td>Month close</td><td>Ledger reconciliation; forecast accuracy (actual / day-1 Commit) by pod</td><td>Finance, RevOps</td></tr></table>
    <h3>7.4 Who does what</h3>
    <table><tr><th>Activity</th><th>Founder</th><th>RevOps</th><th>Pod managers</th><th>SDRs / desk</th><th>AEs</th><th>Finance</th></tr>
    <tr><td>CRM rules and automation</td><td>A</td><td>R</td><td>C</td><td>I</td><td>I</td><td>C</td></tr>
    <tr><td>Weekly pipeline run and data-quality audit</td><td>I</td><td>R/A</td><td>I</td><td>I</td><td>I</td><td>I</td></tr>
    <tr><td>Forecast submission and accuracy</td><td>A</td><td>C</td><td>R</td><td>-</td><td>R</td><td>C</td></tr>
    <tr><td>Exception reviews (fields, slips, ownership)</td><td>I</td><td>C</td><td>R/A</td><td>-</td><td>R</td><td>-</td></tr>
    <tr><td>Discount approvals over 15%</td><td>A</td><td>-</td><td>R</td><td>-</td><td>C</td><td>C</td></tr>
    <tr><td>Existing-client desk cadence</td><td>I</td><td>C</td><td>A</td><td>R</td><td>R (meetings)</td><td>-</td></tr>
    <tr><td>Booking evidence and ledger reconciliation</td><td>I</td><td>C</td><td>C</td><td>-</td><td>R</td><td>A</td></tr>
    <tr><td>Holdout integrity (no contact with holdout accounts)</td><td>I</td><td>A</td><td>R</td><td>R</td><td>R</td><td>-</td></tr></table>
    <p class=small>R = responsible, A = accountable, C = consulted, I = informed.</p>
    <h3>7.5 Headline metric definitions and dashboards</h3>
    <p><b>Bookings</b>: ex-tax INR value of deals won, dated by the Closed Won stamp; system of record is the ledger. <b>Deal value</b>: sum of line items. <b>Open pipeline</b>: deals before Closed Won, excluding duplicates, shells and test accounts. <b>Live pipeline</b>: open and not stale.
    <b>Coverage</b>: live pipeline closable in the period / bookings still needed. <b>Win rate</b>: won / (won + lost + cold), by count and value. <b>Sales cycle</b>: create to Closed Won stamp. <b>Forecast accuracy</b>: actual / day-1 Commit. <b>Collections</b>: paid / invoiced, credit notes netted.
    <b>Data health</b>: share of open deals passing every rule in 7.1.</p>
    <table><tr><th>Audience</th><th>What they see</th><th>Refresh</th></tr>
    <tr><td>Founder</td><td>Booked vs plan; forecast base / low / high vs commit and stretch; live coverage by pod; forecast accuracy; motion scorecards incl. holdout lift; data health; collections</td><td>Weekly</td></tr>
    <tr><td>Pod manager</td><td>Pod bookings vs quota; rep attainment; live pipeline by stage and age; stale, orphan and exception lists; closes due in 14 days; desk funnel for the pod; discount approvals</td><td>Daily</td></tr>
    <tr><td>Rep / desk</td><td>Quota and attainment; deals needing action; today's call and LinkedIn queue from the wave list (holdout hidden); open qualification gaps</td><td>Daily</td></tr></table>""")

    # 8 ----------------------------------------------------------------------------------------------
    lo95 = wilson_low(ec_wr, ec_n)
    hd = R["holdout_design"]
    s.append(f"""<h2 class=pb>8. Execution calendar: 30 / 60 / 90 days (Day 1 = Monday 2 November 2026)</h2>
    <table><tr><th>Window</th><th>Focus</th><th>Track every week</th><th>Governance work</th></tr>
    <tr><td><b>Days 0-30</b><br>2 Nov - 1 Dec</td><td><ul><li>CRM hygiene: orphaned deals reassigned by 13 Nov; stale list reviewed</li><li>Target list and scoring validated by pod managers (spot-check 30 accounts each)</li>
    <li>Wave 1 outreach from 2 Nov; Wave 2 from 30 Nov</li><li>LinkedIn SLA live 16 Nov; Enterprise desk from 9 Nov</li><li>Quotas re-issued; expo bookings cancelled</li></ul></td>
    <td>Reach rate, LinkedIn reply rate, meetings per 100 accounts touched, data-health %, desk hours per account (cost per account worked = hours x loaded hourly cost, from payroll)</td>
    <td>Monday run live; forecast deadline and Friday audit start; rules specified and tested in sandbox</td></tr>
    <tr><td><b>Days 31-60</b><br>2 Dec - 31 Dec</td><td><ul><li>Qualify Wave 1 opportunities with the 8 questions</li><li>Refine scripts from call-note signals</li><li>Rebalance desk hours by pod</li><li>Wave 3 from 28 Dec</li></ul></td>
    <td>Qualified opportunities, pipeline created, average opportunity value, opportunity to proposal rate, days from first touch to opportunity</td>
    <td>CRM rules and derived forecast categories live 1 Dec; exception reviews in pod calls; dashboards v1</td></tr>
    <tr><td><b>Days 61-90</b><br>1 Jan - 31 Jan</td><td><ul><li>Close Wave 1-2 opportunities</li><li>Read the holdout at day 84</li><li>Motion profitability (hours per won deal)</li><li>Scale / stop decision; Wave 4 from 25 Jan (incl. holdout accounts)</li></ul></td>
    <td>Closed-won bookings, incremental opportunities vs holdout, win rate, desk hours per opportunity, bookings per desk FTE</td>
    <td>First monthly ledger reconciliation and forecast-accuracy review; FY28 planning inputs (Enterprise capacity, quota at 110-120% of target)</td></tr></table>
    <h3>Stop, fix and scale criteria for M1 (derived from the data and the base funnel)</h3>
    <table><tr><th>Checkpoint</th><th>Metric</th><th>Fix if below</th><th>Scale if at or above</th><th>Why this threshold</th></tr>
    <tr><td>Week 4</td><td>Reach rate</td><td>43%</td><td>60%</td><td>43% is the single-call connect rate in the activity log; a full cadence should beat one call. 60% is the base plan.</td></tr>
    <tr><td>Week 4</td><td>Meetings per 100 accounts touched</td><td>17</td><td>33</td><td>Half the base funnel (60% x 55%); at base the plan holds.</td></tr>
    <tr><td>Week 8 (first 20 decided)</td><td>Opportunity win rate</td><td>{pop_wr:.0%} (stop)</td><td>{lo95:.0%}</td><td>Below {pop_wr:.0%} = no better than any other cross-sell (population rate); {lo95:.0%} = lower 95% bound of the historical existing-client win rate ({ec_wr:.0%}, n={ec_n}).</td></tr>
    <tr><td>Day 84</td><td>Lift vs holdout in deals opened in the lead pillar</td><td>Below {hd.iloc[0]['minimum_detectable_lift_pts']:.0f} pts: not proven, stay at 4 FTE and fix</td><td>{hd.iloc[0]['minimum_detectable_lift_pts']:.0f} pts or more: add 2 FTE and extend to new CRQ clients</td><td>{hd.iloc[0]['minimum_detectable_lift_pts']:.1f} points is the minimum detectable lift for the primary metric (section 5).</td></tr></table>
    <h3>What we will deliberately not do</h3>
    <ul><li>No email campaigns of any kind.</li><li>No new expo booths or sponsorships in FY27.</li><li>No discount-led quarter-end pushes.</li><li>No new SKUs or bundles before 31 March.</li>
    <li>No re-platforming of the CRM.</li><li>No counting of pipeline that fails the rules toward coverage.</li><li>No hiring beyond the open requisitions for FY27.</li><li>No contact with holdout accounts before their wave.</li></ul>""")
    return "".join(s)


# =====================================================================================  PART C
def part_c(root: Path, R: dict) -> str:
    pc = R["pc"]
    pv = pc["propensity_validation"]
    ms = R["motion_sizing"].set_index("scenario")
    b = ms.loc["base"]
    pe = R["play_evidence"]
    dq = R["data_quality_log"]
    assets = R["outreach_assets"]
    llm = pc["llm"]["estimate_if_enabled"]
    vc = R["validation_comparison"]
    lk = R["validation_leakage"]
    hd = R["holdout_design"]
    runs_per_month = 52 / 12
    per_acct = llm["est_cost_usd"] / max(llm["accounts"], 1)
    s = []
    s.append(f"""<div class=cover><h1>Part C: One GTM Motion Executed End to End</h1>
    <p class=lead>Existing-client CRQ engine: who to call, what to lead with, what to say, and how we know it worked | Revised edition</p></div>
    <div class=box><b>Run it.</b> <code>python run.py --input data/raw/&lt;export&gt;.xlsx</code>, tested from a clean environment (section 7).
    It cleans the raw workbook, measures the plays, validates the ranking against three alternatives, scores {pc['clients_scored']:,} clients, queues them for a 4-person desk with a holdout,
    generates call scripts and LinkedIn sequences for the top 20, sizes the motion and writes the weekly scorecard. Asset validation failures: {pc['asset_validation_failures']}. Nobody in the workbook was contacted.</div>

    <h2>1. Motion and hypothesis</h2>
    <p><b>Motion:</b> clients who filled in the CRQ, approached by their own account owner with one SKU chosen from a play that has measurably sold to clients like them, and with meetings booked by a 4-person desk.
    <b>Hypothesis:</b> working every eligible client in rank order from 2 November adds <b>INR {b['fy27_incremental_inr'] / 1e7:.1f} Cr</b> of FY27 bookings that the base forecast does not contain (range {ms.loc['low', 'fy27_incremental_inr'] / 1e7:.1f} to {ms.loc['high', 'fy27_incremental_inr'] / 1e7:.1f}).</p>
    <ul><li><b>Highest conversion:</b> existing-client deals win 59% (n=492) vs 32% LinkedIn and 18% outbound; the same clients cold-called by outbound win 18%.</li>
    <li><b>Fastest cycle:</b> 31-day median, so deals started November to January can close by 31 March.</li>
    <li><b>Unworked:</b> 0.7% of programme spend; 1,164 of 1,549 CRQ clients had no existing-client conversation in FY27; at least 75% buy from one pillar.</li>
    <li><b>Specific reason to call:</b> every call cites the client's own CRQ answers. <b>No new headcount:</b> 4 SDRs from shrunk outbound lists.</li></ul>
    <h3>Funnel behind the number (base; Assumptions labelled)</h3>
    <table><tr><th>Stage</th><th class=n>Value</th><th>Basis</th></tr>
    <tr><td>Accounts worked</td><td class=n>{b['accounts_worked']:,.0f}</td><td>Actual list; 4 FTE reach all by {b['last_first_touch']}</td></tr>
    <tr><td>Reached</td><td class=n>{b['reached']:,.0f}</td><td>Assumption 60%</td></tr>
    <tr><td>Meetings</td><td class=n>{b['meetings']:,.0f}</td><td>Assumption 55% of reached</td></tr>
    <tr><td>Opportunities</td><td class=n>{b['opportunities']:,.0f}</td><td>Assumption 70% of meetings</td></tr>
    <tr><td>Proposals</td><td class=n>{b['proposals']:,.0f}</td><td>Actual 69% of existing-client deals reach Scoping</td></tr>
    <tr><td>Wins (eventual)</td><td class=n>{b['expected_wins']:,.0f}</td><td>Actual play win rates x half the channel lift = {b['avg_win_rate']:.1%}</td></tr>
    <tr><td>Average booking value</td><td class=n>INR {b['avg_booking_value_inr'] / 1e5:.1f} L</td><td>Actual median won value of the lead SKU in segment</td></tr>
    <tr><td>Incremental bookings, eventual</td><td class=n>INR {b['incremental_eventual_inr'] / 1e7:.1f} Cr</td><td>x 75% incrementality (a judgment; data brackets overlap at 2-47%, Part B section 1)</td></tr>
    <tr class=tot><td>Incremental, by 31 March</td><td class=n>INR {b['fy27_incremental_inr'] / 1e7:.1f} Cr</td><td>x {b['share_closing_by_31_mar']:.0%} closing in time (31-day cycle)</td></tr></table>

    <h2>2. Cleaned data layer</h2>
    <p><code>src/mitigata/clean.py</code> takes the raw export to <code>data/clean/</code>. It validates the input schema first (every tab and column it reads, non-empty tabs, an FX rate for every currency) and stops with a clear message if anything is missing.
    It never edits the raw file and never silently drops a row: rows are flagged, and every rule writes a line to the data-quality log with the rows and rupees it touched ({len(dq)} rules). All mappings and thresholds live in <code>config.py</code>.</p>
    <table><tr><th>Step</th><th>What it does</th></tr>
    <tr><td>Deduplication</td><td>Accounts on domain (216); deals repeating account + SKU + value within 30 days (75); invoices (39); stage-history rows (783); conflicting quota rows (63)</td></tr>
    <tr><td>Normalisation</td><td>36 lead-source spellings to 7 channels; 27 lost reasons to 9; countries, industries, cities; dd/mm/yyyy text dates; CRQ revenue typed as text</td></tr>
    <tr><td>Currency and value</td><td>Deal value = sum of line items (list x (1 - discount), ex-tax) at the FX Rates tab; GST-inclusive, lakh-typed, extra-zero and placeholder amounts named by a unit-tested rule</td></tr>
    <tr><td>Dates of record</td><td>Bookings dated by the Closed Won stage-history stamp</td></tr>
    <tr><td>Exclusions</td><td>Test accounts, shell records, future-dated activities and notes, junk leads</td></tr></table>
    <p>Proof: the cleaned CRM reproduces the finance ledger's FY27 bookings to within INR 0.19 Cr (0.1%); the raw report is INR 7.98 Cr off.</p>

    <h2>3. Scored target list and its validation</h2>
    <p><b>File:</b> <code>outputs/part_c/target_list.csv</code>, all {pc['clients_scored']:,} clients in queue order, with rank, wave, first-touch week, holdout flag, owner, lead SKU, play and its measured win rate, the CRQ trigger, why-now, second play, what not to lead with, open deals and the latest call-note signal.</p>
    <p><b>priority = rule-based account score (relative to the average client) x play win rate x typical value of the lead SKU in the client's segment x 1.25 if the cyber policy renews within 4 months.</b></p>
    {tbl(pe[pe['play'] != 'other'][['label', 'deals', 'wins', 'raw_win_rate', 'smoothed_win_rate']].rename(columns={'label': 'Play', 'deals': 'Deals', 'wins': 'Wins', 'raw_win_rate': 'Win rate', 'smoothed_win_rate': 'Smoothed'}),
          num_cols=['Deals', 'Wins', 'Win rate', 'Smoothed'], fmt={'Win rate': lambda v: f'{v:.0%}', 'Smoothed': lambda v: f'{v:.0%}'})}
    <p>Only plays with at least 30 historical deals may lead. Pitching a gap that is only an absence (no insurance, no IR retainer, old VAPT, no SOC, no certificate) won 3 times in 140, so those gaps sit in a 'do not lead with' column.</p>
    {tbl(pd.DataFrame({'Ranking (test: clients on 30 Apr 2026)': vc['method'].str[3:], 'AUC': vc['auc'].map(lambda v: f'{v:.3f}'),
                       'Precision top 20%': vc['precision_top_20'].map(lambda v: f'{v:.1%}'), 'Lift top 20%': vc['lift_top_20'].map(lambda v: f'{v:.2f}x'),
                       'Booked / client top 20% (INR L)': (vc['bookings_per_account_top_20'] / 1e5).map(lambda v: f'{v:.1f}')}), num_cols=['AUC', 'Precision top 20%', 'Lift top 20%', 'Booked / client top 20% (INR L)'])}
    {tbl(lk.rename(columns={'check': 'Leakage / calibration check', 'result': 'Result'}))}
    <p><b>Why the rule, not the model.</b> The logistic model's 0.63 AUC fell to about 0.57 when re-trained only on outcomes fully observed before the test date, which is the rule's AUC. The rule's top clients also book more.
    The simpler, hand-checkable rule ranks the live list; the model is retained as a challenger. AUC near 0.57 is modest, but it is enough for prioritisation: the rule's top 20% bought within 180 days at {vc.iloc[1]['precision_top_20']:.0%} against a {pv['test_base_rate']:.0%} base, and booked {vc.iloc[1]['bookings_per_account_top_20'] / vc.iloc[0]['bookings_per_account_top_20']:.1f}x as much per client as random order.</p>

    <h2>4. Outreach assets</h2>
    <p><code>outputs/part_c/outreach/</code>: one file per top-20 treatment account plus <code>ALL_TOP_ACCOUNTS.md</code>; the same content in <code>outreach_assets.csv</code>. Each has a call script (opener, reason from the client's CRQ, three play-specific discovery questions, what we would do, two objections, close) and a three-step LinkedIn sequence.
    All of it is generated by the template engine from the account's data, not written by hand. Validators: connection note under 300 characters (longest {assets['li1_chars'].max()}), no email, no unfilled slots. Example, first account:</p>
    <div class=script>{esc(re.search(r'```\n(.*?)```', R['sample_asset'], re.S).group(1))}</div>

    <h2 class=pb>5. Working automation</h2>
    {ARCH_SVG}
    <table><tr><th>Component</th><th>Status</th><th>Tool</th><th>Why deterministic or LLM</th></tr>
    <tr><td>Schema check, cleaning, FX, dedupe, exclusions</td><td><b>Implemented and executed</b></td><td>Python, pandas</td><td>Must be exact and auditable</td></tr>
    <tr><td>Financial calculations, forecast, bridges</td><td><b>Implemented and executed</b></td><td>Python, pandas</td><td>Never an LLM</td></tr>
    <tr><td>Play evidence, ranking validation, account score</td><td><b>Implemented and executed</b></td><td>pandas, scikit-learn</td><td>Validated against history; explainable</td></tr>
    <tr><td>SKU, owner, contact, queue, holdout</td><td><b>Implemented and executed</b></td><td>Rules in plays.py / scoring.py / run.py</td><td>Business rules; seeded randomisation</td></tr>
    <tr><td>Call-note signals</td><td><b>Implemented and executed</b></td><td>Phrase dictionary (signals.py)</td><td>Notes repeat a small phrase set; validated (decision-maker on call 50% vs 16%)</td></tr>
    <tr><td>Scripts and LinkedIn copy</td><td><b>Implemented and executed</b></td><td>Template engine + validators</td><td>Every fact must be true</td></tr>
    <tr><td>Tone rewrite of copy</td><td><b>Implemented, not executed</b></td><td>Claude API (claude-opus-5-5, effort low, JSON-schema output, refusal fallback)</td><td>Language only; it sees only the template text and is rejected if it adds a number or breaks a rule</td></tr>
    <tr><td>LLM extraction for unmatched call notes</td><td><b>Proposed</b></td><td>Same API</td><td>Only for notes the dictionary cannot read</td></tr>
    <tr><td>CRM write-back of the queue and alerts</td><td><b>Proposed</b></td><td>CRM API</td><td>Today the team works from the CSV files</td></tr></table>

    <h2>6. Cost per run</h2>
    <table><tr><th>Item</th><th class=n>Value</th><th>Source</th></tr>
    <tr><td>Deterministic run (run.py, without PDFs)</td><td class=n>about 50 s</td><td>Measured on a Windows laptop</td></tr>
    <tr><td>Full build incl. deck and documents</td><td class=n>about 70 s</td><td>Measured</td></tr>
    <tr><td>Deterministic compute cost</td><td class=n>INR 0 marginal</td><td>Runs on existing hardware</td></tr>
    <tr><td>LLM tokens used in the submitted run</td><td class=n>0</td><td>run_summary.json (not executed)</td></tr>
    <tr><td>LLM estimate, 20 accounts: input / output tokens</td><td class=n>{llm['est_input_tokens']:,} / {llm['est_output_tokens']:,}</td><td>Estimate: about 4 characters per token, plus reasoning allowance</td></tr>
    <tr><td>LLM estimate per run on {llm['model']} (USD 4 / 20 per million tokens)</td><td class=n>USD {llm['est_cost_usd']:.2f} (INR {llm['est_cost_inr']:.0f})</td><td>Estimate at list price</td></tr>
    <tr><td>Per account</td><td class=n>USD {per_acct:.3f}</td><td>Estimate</td></tr>
    <tr><td>Same on claude-haiku-5-5 (USD 0.10 / 0.50)</td><td class=n>USD {llm['est_cost_usd_haiku_5_5']:.3f}</td><td>Estimate; set MITIGATA_LLM_MODEL</td></tr>
    <tr><td>Monthly, weekly runs ({runs_per_month:.1f} a month), 20 accounts each</td><td class=n>USD {llm['est_cost_usd'] * runs_per_month:.2f}</td><td>Estimate; rewriting all {pc['clients_scored']:,} clients once would be about USD {per_acct * pc['clients_scored']:.0f}</td></tr></table>
    <p class=small>Prices are Anthropic first-party list prices at the time of writing. Check the API account's data-retention settings against the dataset's confidentiality terms before enabling --llm.</p>

    <h2>7. Reproducibility</h2>
    <ul><li><b>One command:</b> <code>python run.py --input &lt;xlsx&gt; [--out-dir .] [--no-reports] [--llm]</code>. Paths are relative; nothing is hard-coded to this machine (the PDF step looks for Edge or Chrome).</li>
    <li><b>Pinned dependencies:</b> <code>requirements.txt</code> (Python 3.12). Tested by cloning the repository into an empty folder, creating a fresh virtual environment, installing the pinned requirements and running <code>run.py</code> end to end.</li>
    <li><b>Input schema validation</b> with clear errors; exit code 2 on bad input.</li>
    <li><b>Tests:</b> <code>python tests/run_tests.py</code>: unit tests on the critical transformations (amount rules, dates, mappings, schema, CRQ triggers, validators, workload arithmetic) and output tests (bridges sum exactly, ledger reconciles within 0.5%, forecast to plan to stretch adds up, list and asset rules).</li></ul>

    <h2>8. Measurement</h2>
    <p><b>Weekly view:</b> <code>weekly_scorecard.csv</code>, one row per week with cumulative targets (accounts touched, reached, meetings, opportunities) and blank actuals, plus holdout opportunities, filled by the desk lead each Monday.</p>
    <p><b>Incrementality:</b> a wait-list holdout of {pc['holdout_accounts']} Wave 1-2 accounts ({int(hd.iloc[0]['treatment_accounts'])} treated), stratified by pod (seed 27) and deferred to the end of the queue.
    Primary metric: deal opened in the lead SKU's pillar within 84 days. Holdout rate {hd.iloc[0]['holdout_baseline_rate']:.1%}, minimum detectable lift {hd.iloc[0]['minimum_detectable_lift_pts']:.1f} points, expected {hd.iloc[0]['expected_lift_pts']:.0f} points.
    Secondary: any new deal (MDE {hd.iloc[1]['minimum_detectable_lift_pts']:.1f}, expected {hd.iloc[1]['expected_lift_pts']:.0f}, power {hd.iloc[1]['power_for_expected_lift']:.0%}); won deal (power {hd.iloc[2]['power_for_expected_lift']:.0%}). Bookings lift is read in Q1 FY28. The formulas are in Part B section 5.</p>
    <p><b>Stop / fix / scale:</b> reach below 43% or meetings below 17 per 100 at week 4: fix the list or message. Win rate below 39% on the first 20 decided deals at week 8: stop (no better than other cross-sell). Lift of {hd.iloc[0]['minimum_detectable_lift_pts']:.0f} points or more in the primary metric at day 84: add 2 FTE and extend to new CRQ clients. All thresholds are derived in Part B section 8.</p>
    <p><b>Tie-back to Part A:</b> the base forecast (INR 334.5 Cr) contains none of this motion. It enters only as M1 on the plan (INR {b['fy27_incremental_inr'] / 1e7:.1f} Cr), and the commit (INR {R['head']['commit_cr']:.0f} Cr) uses only its low case.
    Deals the motion creates enter block B on the next Monday run and are forecast like every other deal, so the forecast learns from real conversion rather than these assumptions.</p>""")
    return "".join(s)


def build(root: str | Path = ".") -> list[Path]:
    root = Path(root)
    R = load(root)
    outs = []
    for name, body in [("Part_B_GTM_Plan", part_b(root, R)), ("Part_C_Executed_Motion", part_c(root, R))]:
        html = f"<!doctype html><html><head><meta charset=utf-8><title>{name}</title><style>{CSS}</style></head><body>{body}</body></html>"
        p = root / "deliverables" / f"{name}.html"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(html, encoding="utf-8")
        html_to_pdf(p, p.with_suffix(".pdf"))
        outs.append(p.with_suffix(".pdf"))
    return outs


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    print(build(ap.parse_args().root))
