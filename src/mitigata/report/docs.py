"""Part B (GTM plan + execution guides) and Part C (executed motion rationale) documents.

    python -m mitigata.report.docs --root .   -> deliverables/Part_B_GTM_Plan.pdf, deliverables/Part_C_Executed_Motion.pdf
"""
from __future__ import annotations

import argparse
import json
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
<text x="42" y="174" font-weight="bold">4. Propensity model</text><text x="42" y="192">logistic, point-in-time</text><text x="42" y="208">AUC 0.63 out of time</text>
<text x="242" y="174" font-weight="bold">5. Score + route</text><text x="242" y="192">lead play, SKU, value,</text><text x="242" y="208">owner, contact, wave</text>
<text x="442" y="174" font-weight="bold">6. Template engine</text><text x="442" y="192">call script + 3 LinkedIn</text><text x="442" y="208">messages from facts</text>
<text x="42" y="294" font-weight="bold">9. Sizing + scorecard</text><text x="42" y="312">funnel x win x value x</text><text x="42" y="328">timing; weekly targets</text>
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
<text x="10" y="434" fill="#52514e">Outputs: target_list.csv (900 ranked, 3 waves), outreach/*.md (top 20), motion_sizing.csv, weekly_scorecard.csv, run_summary.json</text>
<text x="10" y="452" fill="#52514e">Runtime about 1 minute on a laptop; cost INR 0 without --llm; about USD 0.53 per 20 accounts with it (USD 0.01 on claude-haiku-5-5).</text>
</svg>"""


def load(root: Path) -> dict:
    A, B, Cc = root / "outputs" / "part_a", root / "outputs" / "part_b", root / "outputs" / "part_c"
    r = {"head": json.loads((A / "headline.json").read_text()), "pc": json.loads((Cc / "run_summary.json").read_text())}
    for k in ["forecast_summary", "diag_channel_economics", "diag_speed_to_lead", "diag_campaign_roi", "diag_discount_vs_win", "data_quality_log"]:
        r[k] = pd.read_csv(A / f"{k}.csv")
    for k in ["plan_on_a_page", "target_list_existing_clients", "target_list_linkedin_new_logos", "target_list_outbound_calling_new_logos",
              "enterprise_deal_desk_top40", "orphan_deals_to_reassign"]:
        r[k] = pd.read_csv(B / f"{k}.csv")
    for k in ["motion_sizing", "motion_monthly_by_pod", "play_evidence", "propensity_quintile_lift", "propensity_coefficients",
              "ranking_backtest", "note_signal_validation", "weekly_scorecard", "outreach_assets"]:
        r[k] = pd.read_csv(Cc / f"{k}.csv")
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


# =====================================================================================  PART B
def part_b(root: Path, R: dict) -> str:
    H = R["head"]
    fs = R["forecast_summary"]
    base = fs[fs.scenario == "base"]["fy27_landing"].sum() / 1e7
    plan = R["plan_on_a_page"]
    mot = plan["base_cr"].sum()
    ms = R["motion_sizing"]
    mb = ms[ms.scenario == "base"]
    mm = R["motion_monthly_by_pod"]
    mmb = mm[mm.scenario == "base"].pivot_table(index="pod", columns="month", values="inr", aggfunc="sum", sort=False) / 1e7
    ec = R["target_list_existing_clients"]
    li = R["target_list_linkedin_new_logos"]
    ob = R["target_list_outbound_calling_new_logos"]
    ce = R["diag_channel_economics"].set_index("channel")
    sig = R["note_signal_validation"].set_index("signal")
    lf = H["linkedin_facts"]
    cap = capacity_summary(root)
    s = []

    s.append(f"""<div class=cover><h1>FY27 H2 Go-to-Market Plan and Execution Guides</h1>
    <p class=lead>Mitigata Founder's Office | CRM and finance extract as of 31 October 2026 | Plan period 2 November 2026 to 31 March 2027</p></div>
    <div class=box><b>How to use this document.</b> Section 1 is the plan on one page. Section 2 ties the target to people and quota (the model itself is
    <code>outputs/Capacity_and_Target_Model.xlsx</code>). Section 3 describes each motion; section 4 the target lists (files in <code>outputs/part_b/</code>);
    section 5 the playbooks a new hire can use in week one; section 6 the CRM rules, metric definitions, forecast cadence and dashboards; section 7 the 30/60/90-day calendar.
    Part C (the existing-client motion, already run on the data) is documented separately.</div>""")

    # 1 plan on a page
    rows = plan.assign(**{"FY27 base (INR Cr)": plan["base_cr"].map(lambda v: cr(v)),
                          "Range": [f"{cr(a)} to {cr(b)}" for a, b in zip(plan["low_cr"], plan["high_cr"])]})
    rows = rows[["motion", "channel", "FY27 base (INR Cr)", "Range", "confidence", "owner", "note"]]
    rows.columns = ["Motion", "Channel", "FY27 base (INR Cr)", "Range", "Confidence", "Owner", "How it is sized"]
    s.append(f"""<h2>1. The plan on one page</h2>
    <p><b>Where we start.</b> INR {cr(H['booked_ytd_finance_cr'])} Cr is booked (ledger, April to October). The base forecast is <b>INR {cr(base)} Cr</b>
    (range {cr(H['forecast_cr']['low'])} to {cr(H['forecast_cr']['high'])}), INR {cr(398 - base)} Cr short of the INR 398 Cr board target. The shortfall is concentrated in Enterprise
    (INR 82 Cr short), while Mid-Market, Partnerships and SMB will beat their targets.</p>
    <p><b>What the plan adds.</b> Four motions, carried by the three permitted channels (existing clients, LinkedIn, outbound calling), add
    <b>INR {cr(mot)} Cr</b> in the base case, taking FY27 to about <b>INR {cr(base + mot)} Cr</b>. We commit INR 335 Cr and stretch for INR 350 Cr; the rest of the Enterprise ambition moves to FY28 (Part A, slide 11).</p>
    {tbl(rows)}
    <h4>What we stop or shrink, and why</h4>
    <ul><li><b>Platinum expo booths.</b> FinSec Expo 2026 cost INR 1.44 Cr and has returned INR 0.03 Cr; Gulf Security Summit cost INR 0.93 Cr for INR 0.09 Cr. The CISO roundtable (INR 0.20 Cr spend, INR 9.7 Cr won) stays.</li>
    <li><b>Half of Manufacturing and GCC/US outbound calling.</b> Win rates of 11% and 10% against 18-20% for the BFSI and SaaS lists. The freed SDR hours staff the existing-client desk.</li>
    <li><b>Cold-calling existing clients from outbound lists.</b> The same clients win 18% when an SDR cold-calls them and 59% when their account team runs the conversation.</li>
    <li><b>Discounts above 10% without approval.</b> Deals at 20%+ discount win 27.5% against 32.1% at none (n=915 vs 2,277): the discount buys nothing.</li>
    <li><b>Email.</b> Not part of any motion.</li></ul>""")

    # 2 capacity
    c = cap.copy()
    for col in c.columns[1:-1]:
        c[col] = c[col].map(lambda v: cr(v))
    c["Coverage of target"] = cap["Coverage of target"].map(lambda v: f"{v:.2f}x")
    s.append(f"""<h2>2. Capacity and target model</h2>
    <p>The workbook ties the board target to reps, ramp, quota, pipeline coverage and conversion. Every input is a blue cell with its source noted; every output is a formula.
    It has six tabs: <b>Inputs</b> (pod facts from the cleaned data and global levers), <b>Hiring</b> (44 requisitions weighted by status: offer accepted 90%, interviewing 50%,
    no candidates 15%, on hold 0%, then ramped 0/25/50/75/100%), <b>Capacity</b> (bookings the team can deliver at Aug-Oct productivity after attrition and hiring),
    <b>Pipeline_Math</b>, <b>Quota</b> and <b>Scenarios</b>.</p>
    {tbl(c, num_cols=list(c.columns[1:]), cls_last_total=True)}
    <ul><li><b>Capacity view.</b> At Aug-Oct productivity (Enterprise INR 44.5 lakh per ramped AE-month) the team books about INR 133 Cr in Nov-Mar, landing near INR 306 Cr. The pipeline model is higher (INR 335 Cr) because new deals are converting faster; the capacity view is close to the forecast's low case.</li>
    <li><b>Coverage.</b> Enterprise holds live pipeline equal to 0.57x what it still needs for target, against roughly 3.4x needed at its 30% value win rate. No conversion lift closes that.</li>
    <li><b>Quota.</b> H2 quotas today total INR 135 Cr, 60% of what is left to book. Re-issued at 1.15x the commit plan they become about INR 198 Cr.</li>
    <li><b>The board target</b> would need about 85 more fully ramped AEs from 1 November (Scenarios tab). New hires contribute about INR 5 Cr this year; their value is FY28.</li></ul>""")

    # 3 motions
    mo_rows = "".join(f"<tr><td>{p.replace(' Pod', '')}</td>" + "".join(f"<td class=n>{cr(v, 2)}</td>" for v in mmb.loc[p]) + f"<td class=n><b>{cr(mmb.loc[p].sum(), 2)}</b></td></tr>" for p in mmb.index)
    tot = mmb.sum()
    mo_rows += "<tr class=tot><td>Total</td>" + "".join(f"<td class=n>{cr(v, 2)}</td>" for v in tot) + f"<td class=n>{cr(tot.sum(), 2)}</td></tr>"
    pipe1 = [(r.wave, r.opportunities, ec[ec["wave"] == r.wave]["lead_sku_typical_value_inr"].mean() * r.opportunities / 1e7) for r in mb.itertuples()]
    extra_deals = lf["genuine_leads_per_month"] * (lf["sla_conversion"] - lf["current_conversion"]) * 0.5 * lf["lead_deal_win_rate"] / lf["lead_deal_win_rate"]
    s.append(f"""<h2 class=pb>3. Motion design</h2>
    <h3>M1. Existing clients: CRQ-triggered cross-sell (lead motion)</h3>
    <p><b>Segment and persona.</b> The {R['pc']['clients_scored']:,} clients that have filled in the CRQ questionnaire, worked in three waves of 300 (2 Nov, 1 Dec, 4 Jan), ranked by propensity x value of the best validated play.
    Persona depends on the lead SKU: CFO / Finance Controller / Head of Risk for insurance; Compliance Manager / Head of Risk / CISO for compliance; CISO / Head of Information Security for security.
    The account owner runs the conversation, supported by an existing-client desk of redeployed SDRs who book the meetings.</p>
    <p><b>Lead SKUs.</b> Directors and Officers cover and Group Personal Accident where the client already buys insurance from us; a cyber excess layer where the sum insured is below the CRQ's modelled annual loss;
    DPDPA, RBI, SEBI, IRDAI, PCI DSS, GDPR or SOC 2 work where the client named that mandate; ransomware recovery and Gordon AI risk quantification where the client already buys security.</p>
    <p><b>Why the data supports it.</b> Existing-client deals win 59% (n=492) with a 31-day median cycle, against 32% and 75 days on LinkedIn and 18% and 69 days on outbound calling; the programme received 0.7% of spend.
    The plays that win were measured, not assumed: under-insurance 51% (n=35), regulator mandate 45% (n=133), expansion inside an owned pillar 41% (n=284). Gaps that are only an absence won 3 of 140 times and are never the lead.</p>
    <p><b>Expected pipeline.</b> {', '.join(f'{w}: {o:.0f} opportunities, about INR {v:.1f} Cr of pipeline' for w, o, v in pipe1)}. <b>Expected bookings by month (INR Cr, base):</b></p>
    <table><tr><th>Owner pod</th>{''.join(f'<th class=n>{m}</th>' for m in mmb.columns)}<th class=n>FY27</th></tr>{mo_rows}</table>

    <h3>M2. LinkedIn: speed-to-lead and junk filter</h3>
    <p><b>Segment and persona.</b> Inbound LinkedIn form fills (lead-gen ads, organic, Live sessions) from India, UAE, Singapore, UK and USA; buyer titles CISO, Head of Information Security, CIO, CTO, Compliance Manager, CFO.
    Outbound LinkedIn messages to the ranked new-logo list (section 4) from the AE who owns the account's pod.</p>
    <p><b>Lead SKUs.</b> What the prospect asked for (VAPT for an RBI audit, ISO 27001, SOC 2 Type II, cyber insurance, managed SOC); where unstated, cyber insurance (the most-won LinkedIn SKU in most industries).</p>
    <p><b>Why the data supports it.</b> {lf['genuine_leads_per_month']:.0f} genuine leads arrive a month. Conversion falls from 73% when touched within 15 minutes to 22% after 4 hours; today's mix converts {lf['current_conversion']:.0%}.
    A 60-minute rule would move that to about {lf['sla_conversion']:.0%}. We count only half of the difference as caused by speed, because good leads may also be answered first. That is about {extra_deals:.0f} extra opportunities a month, about INR {extra_deals * lf['lead_deal_median_won_inr'] / 1e7:.1f} Cr of new pipeline a month at the median deal size, and INR {cr(plan.loc[1, 'base_cr'])} Cr of FY27 bookings given the 72-day cycle.</p>
    <p><b>Shrink:</b> sponsored content to the generic CISO audience (C11: INR 72 lakh, lowest ROI of the LinkedIn programmes). <b>Keep:</b> LinkedIn Live sessions (INR 2.7-3.6 lakh each; INR 4.5-9.1 Cr won) and founder posts.</p>

    <h3>M3. Enterprise late-stage deal desk</h3>
    <p><b>Scope.</b> The 40 largest live Enterprise deals in Procurement or Negotiation (INR 21.1 Cr; file <code>enterprise_deal_desk_top40.csv</code>). The founder sponsors each deal, there is a weekly 30-minute review, and procurement and legal blockers are escalated within 48 hours.
    <b>Why.</b> 'Procurement or legal blocked' is 7% of losses and late-stage deals in Enterprise carry a 118-day cycle. A 5-point lift in win probability on these deals is worth INR {cr(plan.loc[2, 'base_cr'])} Cr this year.</p>

    <h3>M4. Outbound calling: refocus, don't grow</h3>
    <p><b>Segment and persona.</b> Regulated BFSI and SaaS / IT accounts in India that are not clients: CISO, Head of Information Security, IT Security Manager, Compliance Manager. Trigger lists first: past losses for timing or budget more than 90 days ago,
    and genuine LinkedIn form fills that never converted. <b>Lead SKUs:</b> SOC 2 Type II, ISO 27001, VAPT, DPDPA, cyber insurance. <b>Why:</b> BFSI-CISO and SaaS-compliance campaigns win 18-20% vs 10-11% for Manufacturing and GCC/US.
    This motion is mostly about efficiency: it frees SDR hours for M1. Its FY27 contribution is small and uncertain (INR {cr(plan.loc[3, 'low_cr'])} to {cr(plan.loc[3, 'high_cr'])} Cr).</p>

    <h3>Protect the base: reassign orphaned deals</h3>
    <p>{len(R['orphan_deals_to_reassign'])} open deals (INR {R['orphan_deals_to_reassign']['amount_inr'].sum() / 1e7:.1f} Cr) are owned by reps who left or by nobody; INR 13.6 Cr of the base forecast sits on them.
    Pod managers reassign every one by 13 November, starting from the top of <code>orphan_deals_to_reassign.csv</code> (sorted by expected FY27 value). This adds nothing to the plan; skipping it takes money out of the base.</p>""")

    # 4 lists
    def prev(df, cols, n=10):
        return tbl(df.head(n)[cols].rename(columns=lambda c: c.replace("_", " ")))
    ec_prev = ec.assign(value_lakh=(ec["lead_sku_typical_value_inr"] / 1e5).round(1), win=(ec["play_win_rate"] * 100).round(0).astype(int).astype(str) + "%")
    li_prev = li.assign(value_lakh=(li["typical_value_inr"] / 1e5).round(1))
    ob_prev = ob.assign(value_lakh=(ob["typical_value_inr"] / 1e5).round(1))
    nv = H["new_logo_list_validation"]
    s.append(f"""<h2 class=pb>4. Target company lists</h2>
    <p>Three files, each ranked, each row giving why the account is on the list now and the SKU to lead with. Existing clients come from the CRQ data; new logos come from the account base, with clients, accounts with open deals, test accounts and duplicate records removed.</p>
    <table><tr><th>File (outputs/part_b/)</th><th>Rows</th><th>Ranking logic</th><th>Validation</th></tr>
    <tr><td>target_list_existing_clients.csv</td><td class=n>{len(ec)}</td><td>Propensity (logistic model on CRQ and purchase history) x value of the best validated play; urgency boost when the cyber policy renews within 4 months</td><td>Out of time: AUC {H['part_c']['propensity_validation']['auc_out_of_time']:.2f}; top quintile bought within 180 days at 36% vs 15% for the bottom quintile</td></tr>
    <tr><td>target_list_linkedin_new_logos.csv</td><td class=n>{len(li)}</td><td>Win rate of the account's industry x segment cell on LinkedIn (smoothed) x median deal value, x1.5 for a recent genuine form fill, x1.2 for a past timing / budget loss</td><td>Cell rates from FY26 ranked FY27 deals with AUC {nv['LinkedIn']['auc_out_of_time']:.2f}: weak on its own, so why-now signals dominate the top of the list</td></tr>
    <tr><td>target_list_outbound_calling_new_logos.csv</td><td class=n>{len(ob)}</td><td>Same construction on outbound-calling outcomes; Manufacturing and international accounts excluded</td><td>AUC {nv['Outbound Calling']['auc_out_of_time']:.2f}; same caveat</td></tr></table>
    <h4>Existing clients: first 10 of {len(ec)}</h4>{prev(ec_prev, ['rank', 'wave', 'account_name', 'owner_name', 'lead_sku', 'trigger_signal', 'win', 'value_lakh'])}
    <h4>LinkedIn new logos: first 10 of {len(li)}</h4>{prev(li_prev, ['rank', 'account_name', 'industry', 'segment', 'route_to_pod', 'lead_sku', 'why_now', 'contact_title'])}
    <h4>Outbound calling new logos: first 10 of {len(ob)}</h4>{prev(ob_prev, ['rank', 'account_name', 'industry', 'segment', 'route_to_pod', 'lead_sku', 'why_now', 'contact_title'])}
    <p class=small>Contacts named in the files are for routing inside Mitigata's CRM only. No company or person in the workbook was contacted in preparing this plan.</p>""")

    # 5 playbooks
    dm = sig.loc["authority: decision_maker_engaged"]
    s.append(f"""<h2 class=pb>5. Sales playbooks</h2>
    <p>Rules common to all three playbooks, from the data:</p>
    <div class=box><b>Qualification (log on every call; drives the forecast category).</b> The four signals below are already written in reps' call notes; on closed deals they predict the outcome strongly.
    <table><tr><th>Signal</th><th>Question to ask</th><th class=n>Win rate if yes</th><th class=n>Win rate if no / unclear</th></tr>
    <tr><td>Decision-maker engaged</td><td>"Who signs this off, and can we get 20 minutes with them before the proposal?"</td><td class=n>{dm['win_rate']:.0%} (n={int(dm['deals']):,})</td><td class=n>{sig.loc['authority: unclear', 'win_rate']:.0%} (n={int(sig.loc['authority: unclear', 'deals']):,})</td></tr>
    <tr><td>Budget approved or earmarked</td><td>"Is there a budget line for this, this financial year?"</td><td class=n>{sig.loc['budget: approved', 'win_rate']:.0%}</td><td class=n>{sig.loc['budget: not_approved', 'win_rate']:.0%}</td></tr>
    <tr><td>Dated trigger</td><td>"What happens on what date if this isn't in place: audit, renewal, customer deadline?"</td><td class=n>{sig.loc['timeline: urgent', 'win_rate']:.0%}</td><td class=n>{sig.loc['timeline: vague', 'win_rate']:.0%}</td></tr>
    <tr><td>Procurement path known</td><td>"How many quotes and how long does vendor onboarding take on your side?"</td><td class=n colspan=2>Onboarding friction noted: {sig.loc['friction: procurement_drag', 'win_rate']:.0%}; plan the paperwork early</td></tr></table></div>
    <div class=box><b>Discount guardrails.</b> AE up to 10%; pod manager 10-15%; deal desk (founder + finance) above 15%, only against a multi-year term, a second SKU or a reference.
    Deals discounted 20% or more win less (27.5%) than undiscounted deals (32.1%), so a discount is never the first answer to "price is high".</div>
    <div class=box><b>Handoffs.</b> SDR -> AE when the first meeting is held and logged (not when it is booked); the AE owns the deal from Meeting Fixed.
    AE -> delivery at Signed PO Received: a kickoff call within 5 working days, with the CRQ, line items and the PO attached to the deal. For insurance placements the insurance desk joins from Scoping.
    An existing client is never handed to an SDR for cold outreach; the desk books meetings for the account owner.</div>""")

    # playbook M1
    s.append(f"""<h3>Playbook 1: Existing clients (account owner + existing-client desk)</h3>
    <p><b>Persona:</b> by lead SKU (see M1). Start with the CRQ respondent if their title matches; otherwise the senior buyer for the pillar. <b>Cadence (10 working days):</b> day 1 call + LinkedIn connection note; day 3 LinkedIn message 2; day 4 call;
    day 8 LinkedIn message 3; day 10 final call, then the account goes back to the owner's quarterly review. <b>Opening line:</b> "Hi [name], this is [owner] from Mitigata. We work with you on [what they buy]. I am calling about something specific in your CRQ. Do you have two minutes?"</p>
    <p><b>Call script and LinkedIn sequence:</b> generated per account by the Part C engine. Below is the generated script for the top-ranked account; the other 19 are in <code>outputs/part_c/outreach/</code>.</p>
    <div class=script>{esc(re.search(r'```\n(.*?)```', R['sample_asset'], re.S).group(1))}</div>
    <p><b>Objection handling by play.</b> Under-insured: "Premium is already high" -> excess layers price well below primary, and CRQ controls evidence helps underwriting; "We'll do it at renewal" -> underwriting needs 4-6 weeks, so start now.
    Regulator: "Our team handles compliance" -> we deliver the evidence pack the inspector expects so their time goes on fixing; "Budget is next year" -> fixed-fee gap assessment now, remediation next year.
    Expansion: "Happy with what we have" -> a 30-minute review is free and they keep the findings.</p>
    <p><b>Stage exit criteria specific to this motion:</b> Meeting Fixed needs a CRQ-referenced agenda; Scoping needs the CRQ attached and line items drafted; insurance deals need the current policy schedule uploaded before Procurement.</p>""")

    # playbook M2
    s.append(f"""<h3>Playbook 2: LinkedIn inbound and outbound</h3>
    <p><b>Persona:</b> CISO, Head of Information Security, CIO, CTO, Compliance Manager, CFO (insurance). <b>Triage before any reply:</b> the form fill is junk if the title is student / job seeker / freelancer, the message asks for a job, internship, home antivirus or pitches a service,
    or the country is outside our markets. Junk is closed as Disqualified with that reason, never routed. <b>SLA:</b> every genuine lead is touched within 60 minutes in business hours (target 15); out-of-hours leads by 10:00 next working day; unassigned after 15 minutes goes to the SDR team lead.</p>
    <p><b>Opening line (call, within the hour):</b> "Hi [name], [SDR] from Mitigata. You asked about [what they asked for] a few minutes ago. I have two questions so the right specialist calls you back today."
    <b>Qualifying questions:</b> (1) What is driving it: audit, customer demand, renewal, incident? (2) Is there a date? (3) Who else signs off? (4) Have you worked with a provider on this before?</p>
    <p><b>LinkedIn sequence (outbound to the ranked list).</b> Day 0 connection note (under 300 characters): "Hi [name], [rep] from Mitigata. We work with [n] [industry] companies on [lead SKU]. Happy to share what they found, if useful."
    Day 3: one insight tied to their trigger (an RBI circular, a DPDPA deadline, a sector incident), no attachment. Day 8: a specific ask: "Would 20 minutes on Tuesday or Thursday work?" Then stop; recycle to nurture after 30 days.</p>
    <p><b>Objections.</b> "Just researching" -> offer the 1-page summary in a LinkedIn message and a 15-minute call in two weeks; "Send pricing" -> give a range for their size and book scoping to firm it up; "We have a vendor" -> ask when the contract renews and what they would change.</p>""")

    # playbook M4
    s.append(f"""<h3>Playbook 3: Outbound calling (regulated BFSI and SaaS)</h3>
    <p><b>Persona:</b> CISO / Head of Information Security (BFSI), Compliance Manager / CTO (SaaS). <b>List order:</b> past timing / budget losses first (the reason may have expired), then unconverted genuine form fills, then ICP-fit accounts.
    <b>Opening line:</b> "Hi [name], [SDR] from Mitigata. We help [BFSI / SaaS] teams get through [RBI / SEBI / SOC 2] audits with the evidence ready. Is your next audit date fixed yet?"</p>
    <p><b>Call script.</b> (1) Permission: "Do you have 60 seconds?" (2) Trigger: audit date, customer security questionnaire, renewal. (3) Two discovery questions: what did the last audit flag, and who owns remediation. (4) Offer: a 20-minute scoping call with an AE. (5) Close: book the slot while on the call.
    <b>Cadence:</b> 3 calls and 2 LinkedIn touches over 8 working days; voicemail on call 2 only. <b>Objections:</b> "Not now" -> "When is the audit?", log the date and set a task 8 weeks before it. "Send something" -> LinkedIn one-pager and a follow-up date.</p>
    <p><b>Exit to AE:</b> meeting held with a named trigger and date. Calls to Manufacturing and GCC/US accounts drop to half their current hours.</p>""")

    # 6 governance
    s.append(f"""<h2 class=pb>6. Governance and reporting system</h2>
    <h3>6.1 CRM rules that stop the problems we found from recurring</h3>
    <table><tr><th>Problem found (rows affected)</th><th>Rule in the CRM</th><th>Owner</th></tr>
    <tr><td>Amounts typed in lakhs, with extra zeros, GST included or placeholders (490 deals)</td><td>Deal amount is read-only, calculated as the sum of line items (list x (1 - discount), ex-tax). A deal cannot leave Questionnaire without line items.</td><td>RevOps</td></tr>
    <tr><td>Blank amounts (311 deals)</td><td>As above; a deal with no line items is excluded from pipeline reports and flagged to its owner daily.</td><td>RevOps</td></tr>
    <tr><td>Duplicate deals (75) and accounts (216)</td><td>Duplicate check on create: same account domain + SKU + value within 30 days blocks the save. Account domain is unique.</td><td>RevOps</td></tr>
    <tr><td>Close date as text, blank or before create date (536)</td><td>Date picker only; close date must be on or after today for open deals and after the create date.</td><td>RevOps</td></tr>
    <tr><td>Won deals with no stage path (259)</td><td>Closed Won only from Invoice Sent; stage changes are system-stamped and cannot be edited.</td><td>RevOps</td></tr>
    <tr><td>Deal pod differs from owner's pod (462)</td><td>Pod is derived from the owner, not typed.</td><td>RevOps</td></tr>
    <tr><td>Open deals owned by leavers (245) or nobody (15)</td><td>The leaver checklist includes reassignment; a deal cannot be saved without an active AE owner.</td><td>Pod managers</td></tr>
    <tr><td>36 free-text lead sources; 27 lost reasons</td><td>Picklists: 7 channels; 9 lost reasons (mandatory on Lost / Cold); competitor mandatory when the reason is a competitor.</td><td>RevOps</td></tr>
    <tr><td>Forecast category typed freely (378 blank, 72 Commit at Questionnaire)</td><td>Category derived from stage + qualification fields (below); reps can lower it, not raise it.</td><td>RevOps</td></tr>
    <tr><td>Test accounts and shell records (22)</td><td>Test accounts live in a sandbox; deals without stage history are not reportable.</td><td>RevOps</td></tr>
    <tr><td>Conflicting duplicate quota rows (63)</td><td>One quota record per rep-month, loaded by finance and locked.</td><td>Finance</td></tr>
    <tr><td>Duplicate invoices (39); won deals never invoiced (INR 7.3 Cr)</td><td>Invoice ID unique; daily exception report of Closed Won deals with no invoice after 15 days.</td><td>Finance</td></tr></table>

    <h3>6.2 Stage definitions, exit criteria and required fields</h3>
    <table><tr><th>Stage</th><th>Exit criteria (all required to move forward)</th><th>Required fields</th><th>Forecast category</th></tr>
    <tr><td>Lead</td><td>Passed junk triage; ICP fit; named contact with title</td><td>Channel, campaign, account, contact</td><td>Excluded</td></tr>
    <tr><td>Meeting Fixed</td><td>First meeting held and logged (SDR -> AE handoff)</td><td>Meeting date, trigger (audit / renewal / incident / customer)</td><td>Pipeline</td></tr>
    <tr><td>Demo & Requirements</td><td>Requirements captured; decision-maker named</td><td>Decision-maker contact, trigger date</td><td>Pipeline</td></tr>
    <tr><td>Questionnaire</td><td>CRQ / scoping questionnaire returned</td><td>Questionnaire attached</td><td>Pipeline</td></tr>
    <tr><td>Scoping (Sales Ops)</td><td>Line items priced; proposal sent</td><td>Line items, currency, discount</td><td>Pipeline</td></tr>
    <tr><td>Procurement</td><td>Budget confirmed; economic buyer engaged; vendor onboarding started</td><td>Budget status, procurement contact, onboarding steps</td><td>Best Case</td></tr>
    <tr><td>Negotiation</td><td>Terms agreed in principle; discount within guardrail or approved</td><td>Approval reference if discount &gt; 10%</td><td>Commit if decision-maker engaged and budget approved; else Best Case</td></tr>
    <tr><td>Signed PO Received</td><td>PO uploaded; PO value = line items</td><td>PO number, PO file</td><td>Commit</td></tr>
    <tr><td>Invoice Request / Sent</td><td>Invoice raised and linked; delivery kickoff booked</td><td>Invoice ID, kickoff date</td><td>Commit</td></tr>
    <tr><td>Closed Won</td><td>Booked by finance</td><td>Booking month (system)</td><td>Closed</td></tr>
    <tr><td>Closed Lost / Cold</td><td>Reason from picklist</td><td>Lost reason, competitor</td><td>Excluded</td></tr></table>

    <h3>6.3 Ageing rules</h3>
    <ul><li>No activity for 21 days: reminder to the rep. 45 days: flagged to the pod manager.</li>
    <li>Close date passed: the rep updates it within 3 working days or the deal moves to a 'needs review' view that does not count toward coverage.</li>
    <li>Two of three stale signals (close date passed, no activity 45 days, in stage longer than 90% of past winners): excluded from the forecast and coverage until updated.</li>
    <li>120 days with no activity: auto-closed as Cold, 'No decision / went dark'.</li>
    <li>Close date pushed 3 times: needs pod-manager sign-off to push again.</li></ul>

    <h3>6.4 Forecast cadence</h3>
    <table><tr><th>When</th><th>What</th><th>Who</th></tr>
    <tr><td>Monday 07:00</td><td>Pipeline re-run (<code>python -m mitigata.run_all</code>) on the overnight export: cleaned data, model forecast, stale and orphan lists, motion scorecards</td><td>RevOps (scheduled)</td></tr>
    <tr><td>Monday by 09:30</td><td>Reps update close dates, next steps and qualification fields</td><td>AEs</td></tr>
    <tr><td>Monday 11:00 (30 min per pod)</td><td>Pod call: Commit deals, slipped deals, stale list, motion funnel</td><td>Pod manager</td></tr>
    <tr><td>Tuesday 10:00</td><td>Founder roll-up: pod calls vs model forecast; gaps above 10% explained deal by deal</td><td>Founder's Office</td></tr>
    <tr><td>Month start</td><td>Snapshot of calls and model stored; accuracy (actual / call) reported for each pod</td><td>RevOps</td></tr>
    <tr><td>Monthly / board</td><td>Board pack: booked (ledger), forecast base / low / high, coverage, motion results</td><td>Founder's Office</td></tr></table>

    <h3>6.5 Headline metrics: one definition each</h3>
    <p><b>Bookings</b>: ex-tax INR value of deals won, dated by the Closed Won stage stamp; system of record is the finance ledger. <b>Deal value</b>: sum of line items. <b>Open pipeline</b>: deals before Closed Won, excluding duplicates, shells and test accounts.
    <b>Live pipeline</b>: open and not stale. <b>Coverage</b>: live pipeline closable in the period / bookings still needed. <b>Win rate</b>: won / (won + lost + cold), by count and by value, deals closed in the period. <b>Sales cycle</b>: create date to Closed Won stamp, median and 75th percentile.
    <b>Forecast accuracy</b>: actual / Commit call made on day 1 of the month. <b>Collections</b>: paid / invoiced, ex-tax, credit notes netted. <b>Data health</b>: share of open deals passing every rule in 6.1.</p>

    <h3>6.6 Dashboards</h3>
    <table><tr><th>Audience</th><th>What they see</th><th>Refresh</th></tr>
    <tr><td>Founder</td><td>Booked vs plan (ledger); forecast base/low/high vs commit and stretch; live coverage by pod; forecast accuracy trend; M1-M4 scorecards; data health; collections and overdue; orphaned and stale value</td><td>Weekly (Monday)</td></tr>
    <tr><td>Pod manager</td><td>Pod bookings vs quota; rep attainment; live pipeline by stage and age; stale and orphan lists; deals missing required fields; closes due in 14 days; motion funnel for the pod's accounts; discount approvals pending</td><td>Daily</td></tr>
    <tr><td>Rep</td><td>Quota and attainment; my deals needing action (close date passed, no activity, missing fields); today's call and LinkedIn queue from the wave list; my open qualification gaps</td><td>Daily</td></tr></table>""")

    # 7 calendar
    s.append(f"""<h2 class=pb>7. Execution calendar: 30 / 60 / 90 days</h2>
    <table><tr><th>Window</th><th>What happens</th><th>Owner</th><th>Depends on</th></tr>
    <tr><td><b>Days 1-30</b><br>2 Nov - 1 Dec</td><td>
    <ul><li>Weekly pipeline run live (Monday 07:00).</li><li>Orphaned deals reassigned by 13 Nov.</li><li>Existing-client desk stood up (10 SDRs from halved Manufacturing / GCC-US calling plus account owners); Wave 1 (300 accounts) from 2 Nov.</li>
    <li>LinkedIn 60-minute SLA and junk filter from 16 Nov; unassigned-lead alert.</li><li>Enterprise deal desk: top 40 deals, weekly founder review from 9 Nov.</li><li>H2 quotas re-issued at 1.15x the commit plan; expo bookings cancelled.</li><li>CRM rules in 6.1 specified and tested in sandbox.</li></ul></td>
    <td>Founder's Office; pod managers; SDR lead; RevOps</td><td>Board approval of the re-based number and re-allocated budget</td></tr>
    <tr><td><b>Days 31-60</b><br>2 Dec - 31 Dec</td><td>
    <ul><li>Wave 2 from 1 Dec.</li><li>Week-4 checkpoint on Wave 1 (stop / fix / continue: Part C section 6).</li><li>CRM rules and derived forecast categories live 1 Dec; weekly forecast call on cleaned data.</li>
    <li>Outbound refocus lists live; manufacturing / GCC hours halved.</li><li>Dashboards v1 for founder and pod managers.</li></ul></td>
    <td>RevOps; pod managers</td><td>CRM admin time; line items on all open deals</td></tr>
    <tr><td><b>Days 61-90</b><br>1 Jan - 31 Jan</td><td>
    <ul><li>Wave 3 from 4 Jan.</li><li>Week-8 decision: double M1 (next 900 accounts, +4 people) or shrink to the top 300.</li><li>Q4 forecast locked; slipped-deal review.</li><li>FY28 plan inputs: Enterprise capacity, quota at 110-120% of target, hiring for Q1 FY28 ramp.</li></ul></td>
    <td>Founder's Office; Finance</td><td>Wave 1-2 results; hiring pipeline</td></tr></table>
    <h3>Leading indicators reviewed every week</h3>
    <table><tr><th>Motion</th><th>Indicator</th><th>Base target</th></tr>
    <tr><td>M1 Existing clients</td><td>Accounts touched; reached; meetings held; opportunities; pipeline INR; wins</td><td>75 touched, 45 reached, 25 meetings, 17 opportunities a week per wave (weekly_scorecard.csv)</td></tr>
    <tr><td>M2 LinkedIn</td><td>Median first-response minutes; share touched within 60 minutes; junk share; lead to opportunity conversion</td><td>Under 30 min; over 90%; under 30%; 55-60%</td></tr>
    <tr><td>M3 Enterprise desk</td><td>Top-40 deals moving stage; slipped close dates; blockers open over 48 hours</td><td>At least 8 moves a week; zero unexplained slips</td></tr>
    <tr><td>M4 Outbound</td><td>Connects and meetings per SDR-hour by list</td><td>BFSI / SaaS lists at least 1.5x Manufacturing / GCC</td></tr>
    <tr><td>Hygiene</td><td>Stale share of pipeline value; data health; orphaned deals</td><td>Below 25%; above 95%; zero</td></tr></table>
    <h3>What we will deliberately not do</h3>
    <ul><li>No email campaigns of any kind.</li><li>No new expo booths or sponsorships in FY27.</li><li>No discount-led quarter-end pushes; the guardrails apply in March too.</li>
    <li>No new SKUs or bundles before 31 March: sell what the CRQ and history say sells.</li><li>No re-platforming of the CRM; the rules go into the current one.</li>
    <li>No counting of pipeline that fails the rules toward coverage, even if it makes the number look better.</li><li>No hiring beyond the open requisitions for FY27; new hires are for FY28.</li></ul>""")
    return "".join(s)


# =====================================================================================  PART C
def part_c(root: Path, R: dict) -> str:
    pc = R["pc"]
    pv = pc["propensity_validation"]
    ms = R["motion_sizing"]
    tot = ms.groupby("scenario")[["opportunities", "expected_wins", "fy27_incremental_bookings_inr"]].sum()
    fun = pc["sizing_params"]["funnel"]
    pe = R["play_evidence"]
    coefs = R["propensity_coefficients"]
    lift = R["propensity_quintile_lift"]
    rb = R["ranking_backtest"]
    dq = R["data_quality_log"]
    assets = R["outreach_assets"]
    llm = pc["llm"]["estimate_if_enabled"]
    b = fun["base"]
    n = 900
    reached, meet, opp = n * b["reach"], n * b["reach"] * b["meeting"], n * b["reach"] * b["meeting"] * b["opportunity"]
    s = []
    s.append(f"""<div class=cover><h1>Part C: One GTM Motion Executed End to End</h1>
    <p class=lead>Existing-client CRQ engine: who to call, what to lead with, what to say, and how we know it worked</p></div>
    <div class=box><b>Run it.</b> <code>python -m mitigata.motion.run --raw data/raw/&lt;export&gt;.xlsx --out outputs/part_c</code> (or <code>python -m mitigata.run_all</code> for Parts A-C).
    It reads the raw workbook, cleans it, measures the plays, fits and validates the model, scores {pc['clients_scored']:,} clients, writes the ranked list, generates call scripts and LinkedIn sequences for the top 20, and sizes the motion.
    It finished in {pc['runtime_s']:.0f} seconds on a laptop with {pc['asset_validation_failures']} asset validation failures. Nobody in the workbook was contacted.</div>

    <h2>1. Motion and hypothesis</h2>
    <p><b>Motion:</b> existing clients who have filled in the CRQ questionnaire, approached by their own account owner, with one SKU chosen from a play that has measurably sold to clients like them.
    <b>Hypothesis:</b> clients worked this way convert at about 1.3x what the same plays convert at across all channels, close inside a quarter, and add INR {tot.at['base', 'fy27_incremental_bookings_inr'] / 1e7:.1f} Cr of FY27 bookings
    (range {tot.at['low', 'fy27_incremental_bookings_inr'] / 1e7:.1f} to {tot.at['high', 'fy27_incremental_bookings_inr'] / 1e7:.1f}) that the base forecast does not already contain.</p>
    <p><b>Why it is the best first bet.</b></p>
    <ul><li><b>Highest conversion we have.</b> Existing-client deals win 59% (n=492) against 32% on LinkedIn and 18% on outbound. The same clients cold-called by outbound win 18%.</li>
    <li><b>Fastest cycle.</b> 31-day median, so deals started in November to January can still close by 31 March; Enterprise new business takes 118 days.</li>
    <li><b>Unworked.</b> 0.7% of programme spend; 1,164 of 1,549 CRQ clients had no existing-client conversation in FY27; at least 75% of clients buy from only one pillar.</li>
    <li><b>Data we already own.</b> The CRQ records each client's controls, insurance, regulators and modelled loss, so every call has a specific, verifiable reason.</li>
    <li><b>No new headcount.</b> It runs on account owners plus SDR hours freed from the weakest outbound lists.</li></ul>
    <p><b>Assumptions behind the number</b> (all editable in <code>motion/run.py</code>):</p>
    {tbl(pd.DataFrame([{"Assumption": k, **{s_: fun[s_][k] for s_ in ["low", "base", "high"]}} for k in ["reach", "meeting", "opportunity", "channel_lift", "incremental"]]).assign(Assumption=lambda d: d["Assumption"].map({
        "reach": "Accounts reached (call connect or LinkedIn reply) over a 10-day cadence", "meeting": "Meetings held / reached", "opportunity": "Opportunities / meetings held",
        "channel_lift": "Share of the measured existing-client channel lift applied to play win rates", "incremental": "Share that would not have happened anyway"})), num_cols=["low", "base", "high"])}
    <p class=small>Reach is anchored on the activity log (43% of calls connect, 37% of LinkedIn messages get a reply, per touch). Win rates are each account's play win rate, lifted toward the {pc['sizing_params']['existing_client_channel_win_lift']:.2f}x existing-client channel effect, capped at 85%.
    Timing applies the existing-client create-to-won distribution (median {pc['sizing_params']['create_to_won_days_p50']:.0f} days) from 14 days after each wave starts.</p>

    <h2>2. Cleaned data layer</h2>
    <p><code>src/mitigata/clean.py</code> takes the raw export to analysis-ready tables in <code>data/clean/</code>. It never edits the raw file, never silently drops a row (rows are flagged), and writes a data-quality log with the rows and rupees each rule touched. It reruns on a fresh export with no manual fixes; every mapping lives in <code>config.py</code>.</p>
    <table><tr><th>Step</th><th>What it does</th></tr>
    <tr><td>Deduplication</td><td>Accounts merged on email domain (216); deals that repeat account + SKU + value within 30 days (75, furthest stage kept); invoices (39); stage-history rows (783); conflicting quota rows (63)</td></tr>
    <tr><td>Normalisation</td><td>36 lead-source spellings to 7 channels; 27 lost reasons to 9; countries, industries, cities; dd/mm/yyyy text dates; CRQ revenue typed as text</td></tr>
    <tr><td>Currency and value</td><td>Deal value = sum of line items (list x (1 - discount), ex-tax) converted at the FX Rates tab; detects GST-inclusive, lakh-typed, extra-zero and placeholder amounts</td></tr>
    <tr><td>Dates of record</td><td>Bookings dated by the Closed Won stage-history stamp, not the typed close date</td></tr>
    <tr><td>Exclusions</td><td>Test accounts, shell records (no history, activity or line items), future-dated activities and notes, junk leads</td></tr>
    <tr><td>Hygiene flags</td><td>Stale (2 of 3 signals), orphaned owner, pod credited to owner's pod, overridden probabilities, inconsistent forecast categories</td></tr></table>
    <p>Proof it is right: the cleaned CRM reproduces the finance ledger's FY27 bookings to within INR 0.19 Cr (0.1%), while the raw report is INR 7.98 Cr off (Part A, slide 3). The {len(dq)} rules and their sizes are in <code>outputs/part_a/data_quality_log.csv</code>.</p>

    <h2>3. Scored target list</h2>
    <p><b>File:</b> <code>outputs/part_c/target_list.csv</code>: 900 accounts in three waves (full ranking of {pc['clients_scored']:,} in <code>target_list_full.csv</code>). Each row has the rank, wave, owner, lead SKU, the play and its measured win rate, the trigger signal read from the CRQ,
    a 'why now' (cyber policy renewal within 4 months), the second-best play, what not to lead with, open deals to coordinate with, and the latest call-note signal.</p>
    <h3>The scoring model</h3>
    <p><b>priority = propensity (relative to the average client) x play win rate x typical value of the lead SKU in the client's segment x 1.25 if the cyber policy renews within 4 months.</b></p>
    <p><b>Propensity</b> is a logistic regression on a point-in-time panel: at four month-ends, every client with a CRQ on file is a row described only by what was known then; the label is 'started a new deal that was won within 180 days'.
    Its coefficients are published (<code>propensity_coefficients.csv</code>); the strongest are already buying from two pillars, the CRQ score, an IR retainer in place, Enterprise segment and phishing as top concern.</p>
    <p><b>Plays</b> are measured on 1,000+ closed deals with existing clients created after their CRQ. Only plays with at least 30 deals can lead; thinner ones are offered as the second play.</p>
    {tbl(pe[pe['play'] != 'other'][['label', 'deals', 'wins', 'raw_win_rate', 'smoothed_win_rate']].rename(columns={'label': 'Play', 'deals': 'Deals', 'wins': 'Wins', 'raw_win_rate': 'Win rate', 'smoothed_win_rate': 'Smoothed'}),
          num_cols=['Deals', 'Wins', 'Win rate', 'Smoothed'], fmt={'Win rate': lambda v: f'{v:.0%}', 'Smoothed': lambda v: f'{v:.0%}'})}
    <p>The table changed the design: pitching a client the thing their CRQ says they lack (no insurance, no IR retainer, old VAPT, no SOC, no certificate) won 3 times in 140. Those gaps are now an explicit 'do not lead with' column.</p>
    <h3>Validation against historical wins</h3>
    <p>Trained on month-ends up to February 2026 and tested on April 2026 (n = {pv['test_rows']}, base rate {pv['test_base_rate']:.0%}). <b>AUC {pv['auc_out_of_time']:.2f}</b>, against {pv['auc_baseline_rank_by_annual_loss']:.2f} for the obvious alternative of ranking by modelled annual loss.</p>
    {tbl(lift.rename(columns={'quintile': 'Quintile', 'accounts': 'Clients', 'bought_within_180d': 'Bought within 180 days', 'booked_inr_per_account': 'Booked per client (INR)'}),
          num_cols=['Clients', 'Bought within 180 days', 'Booked per client (INR)'], fmt={'Bought within 180 days': lambda v: f'{v:.0%}', 'Booked per client (INR)': lambda v: f'{v:,.0f}'})}
    <p>The top 20% of clients booked INR {rb.iloc[-1]['booked_inr_per_account'] / 1e5:.1f} lakh each in the following 180 days against INR {rb.iloc[0]['booked_inr_per_account'] / 1e5:.1f} lakh for the bottom half: working the list in rank order is worth about 3x working it at random.</p>

    <h2>4. Outreach assets</h2>
    <p><code>outputs/part_c/outreach/</code> holds one file per top-20 account (and <code>ALL_TOP_ACCOUNTS.md</code>); <code>outreach_assets.csv</code> holds the same in columns. Each has a call script (opener, reason built from the account's CRQ answers, three play-specific discovery questions,
    what we would do, two objections with answers, close) and a three-step LinkedIn sequence. All of it is generated by the workflow from the account's own data; none is hand-written.
    Every asset passes validators before release: connection note under 300 characters (longest: {assets['li1_chars'].max()}), no mention of email, no unfilled slots. Example, account ranked 1:</p>
    <div class=script>{esc(re.search(r'```\n(.*?)```', R['sample_asset'], re.S).group(1))}</div>

    <h2 class=pb>5. Working automation</h2>
    {ARCH_SVG}
    <table><tr><th>Component</th><th>Tool</th><th>Why this and not an LLM</th></tr>
    <tr><td>Cleaning, FX, dedupe, exclusions</td><td>Python / pandas</td><td>Must be exact, auditable and identical on every run.</td></tr>
    <tr><td>Play evidence, propensity, ranking</td><td>pandas, scikit-learn logistic regression</td><td>Needs to be validated against history and explainable to a pod manager; coefficients are readable.</td></tr>
    <tr><td>Play, SKU, owner and contact choice</td><td>Rules in <code>plays.py</code> / <code>scoring.py</code></td><td>Business rules that should change only by decision, not by sampling.</td></tr>
    <tr><td>Call-note signals</td><td>Phrase dictionary (<code>signals.py</code>)</td><td>Notes repeat a small set of phrases; the dictionary is free and validated (decision-maker on call: 50% win vs 16%).</td></tr>
    <tr><td>Scripts and LinkedIn copy</td><td>Template engine + validators</td><td>Every number and fact must be true; templates guarantee it.</td></tr>
    <tr><td>Tone rewrite (optional)</td><td>Claude API, <code>claude-opus-5-5</code>, effort low, JSON-schema output, server-side refusal fallback</td><td>Where an LLM earns its keep: making 20 scripts sound like a person wrote them. It sees only the template text and is rejected if it adds a number or breaks a rule.</td></tr></table>
    <p><b>Cost per run.</b> Deterministic run: INR 0, about one minute. With <code>--llm</code> for 20 accounts: about {llm['est_input_tokens']:,} input and {llm['est_output_tokens']:,} output tokens, roughly USD {llm['est_cost_usd']:.2f} (INR {llm['est_cost_inr']:.0f}) on {llm['model']},
    or USD {llm['est_cost_usd_haiku_5_5']:.2f} if the team sets <code>MITIGATA_LLM_MODEL=claude-haiku-5-5</code>. The submitted assets were produced without the LLM. Before switching it on, confirm the API account's data-retention settings meet the dataset's confidentiality terms.</p>
    <p><b>Switching it on next Monday.</b> Schedule <code>run_all</code> for 07:00 Monday on the overnight export. Each owner receives their rows of <code>target_list.csv</code> for the current wave and the generated scripts. The desk logs touches in the CRM as usual; next Monday's run picks the new deals up automatically.</p>

    <h2>6. Measurement</h2>
    <h3>Expected funnel (base case, 900 accounts over 12 weeks)</h3>
    <table><tr><th>Stage</th><th class=n>Accounts / deals</th><th>Rate</th></tr>
    <tr><td>Accounts worked</td><td class=n>{n}</td><td>3 waves x 300</td></tr>
    <tr><td>Reached</td><td class=n>{reached:.0f}</td><td>{b['reach']:.0%}</td></tr>
    <tr><td>Meetings held</td><td class=n>{meet:.0f}</td><td>{b['meeting']:.0%} of reached</td></tr>
    <tr><td>Opportunities</td><td class=n>{opp:.0f}</td><td>{b['opportunity']:.0%} of meetings</td></tr>
    <tr><td>Wins (eventual)</td><td class=n>{tot.at['base', 'expected_wins']:.0f}</td><td>{tot.at['base', 'expected_wins'] / opp:.0%} of opportunities</td></tr>
    <tr class=tot><td>FY27 incremental bookings</td><td class=n>INR {tot.at['base', 'fy27_incremental_bookings_inr'] / 1e7:.1f} Cr</td><td>after timing and incrementality</td></tr></table>
    <h3>Weekly view</h3>
    <p><code>weekly_scorecard.csv</code> holds a row per week with targets (accounts touched, reached, meetings, opportunities) and blank actual columns the desk lead fills each Monday; the founder dashboard shows actual against target per wave.</p>
    <h3>When to stop, fix or double</h3>
    <ul><li><b>Week 4 (end of Wave 1 cadence):</b> if fewer than 45 meetings are held (half the base rate) or reach is below 35%, pause Wave 2 for a week and fix the list or the message; the call-note signals show which.</li>
    <li><b>Week 8:</b> if opportunities convert below 35% on the first 20 decided deals, shrink to the top 300 accounts and return SDR hours to outbound.</li>
    <li><b>Week 8:</b> if meetings are at or above 33% of accounts touched and Wave 1 pipeline is above INR 12 Cr, <b>double</b>: open the next 900 accounts and add four people to the desk.</li></ul>
    <h3>Tie-back to the Part A forecast</h3>
    <p>The base forecast (INR 334.5 Cr) contains none of this motion; it appears only as M1 on the plan page (INR {tot.at['base', 'fy27_incremental_bookings_inr'] / 1e7:.1f} Cr), which is why the commit (INR 335 Cr) does not depend on it.
    As the motion creates deals they enter block B of the forecast on the next Monday run and are forecast like every other deal, so the forecast learns from the motion's real conversion rather than from these assumptions.
    The 25% haircut for incrementality avoids double counting with block C, which already expects some existing-client deals at the historical rate.</p>""")
    return "".join(s)


def build(root: str | Path = ".") -> list[Path]:
    root = Path(root)
    R = load(root)
    outs = []
    for name, body in [("Part_B_GTM_Plan", part_b(root, R)), ("Part_C_Executed_Motion", part_c(root, R))]:
        html = f"<!doctype html><html><head><meta charset=utf-8><title>{name}</title><style>{CSS}</style></head><body>{body}</body></html>"
        p = root / "deliverables" / f"{name}.html"
        p.write_text(html, encoding="utf-8")
        html_to_pdf(p, p.with_suffix(".pdf"))
        outs.append(p.with_suffix(".pdf"))
    return outs


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    print(build(ap.parse_args().root))
