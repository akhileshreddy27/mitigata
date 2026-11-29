"""Builds outputs/Capacity_and_Target_Model.xlsx: a formula-driven model the
reader can change.  Blue cells are inputs (sourced from the cleaned data, with
the source in column notes); black cells are formulas.

    python -m mitigata.capacity_model --root .
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from . import config as C

PODS = C.SELLING_PODS
MONTHS = ["Nov-26", "Dec-26", "Jan-27", "Feb-27", "Mar-27"]
F = "Arial"
BLUE = Font(name=F, color="0000FF")
BLACK = Font(name=F, color="000000")
GREEN = Font(name=F, color="008000")
BOLD = Font(name=F, bold=True)
TITLE = Font(name=F, bold=True, size=14)
HDR = Font(name=F, bold=True, color="FFFFFF")
HFILL = PatternFill("solid", fgColor="1F4E46")
YEL = PatternFill("solid", fgColor="FFFF00")
THIN = Border(bottom=Side(style="thin", color="BBBBBB"))
CR = '#,##0.0;(#,##0.0);"-"'
PCT = '0.0%;(0.0%);"-"'
NUM = '#,##0.0;(#,##0.0);"-"'
INT = '#,##0;(#,##0);"-"'


def _hdr(ws, row, labels, col=1):
    for i, lab in enumerate(labels):
        c = ws.cell(row=row, column=col + i, value=lab)
        c.font, c.fill = HDR, HFILL
        c.alignment = Alignment(wrap_text=True, vertical="center")
    ws.row_dimensions[row].height = 42


def _inputs(root: Path):
    pa = root / "outputs" / "part_a"
    cap = pd.read_csv(pa / "diag_capacity.csv", index_col=0)
    wr = pd.read_csv(pa / "win_rates_by_pod.csv", index_col=0)
    cyc = pd.read_csv(pa / "sales_cycle_by_pod.csv", index_col=0)
    pip = pd.read_csv(pa / "pipeline_by_pod.csv", index_col=0)
    fs = pd.read_csv(pa / "forecast_summary.csv")
    fb = fs[fs["scenario"] == "base"].set_index("pod")
    targets = pd.read_csv(root / "data" / "clean" / "targets.csv", parse_dates=["month"])
    reps = pd.read_csv(root / "data" / "clean" / "reps.csv", parse_dates=["exit_date", "hire_date"])
    t = targets.merge(reps[["rep_id", "exit_date"]], on="rep_id")
    y = t[(t["month"] >= "2026-08-01") & (t["month"] <= "2026-10-01") & (t["exit_date"].isna() | (t["month"] <= t["exit_date"]))]
    fte_months = y.groupby("pod")["ramp_pct"].sum()
    fin = pd.read_csv(root / "data" / "clean" / "finance_bookings.csv", parse_dates=["month"])
    recent = fin[(fin["month"] >= "2026-08-01") & (fin["month"] <= "2026-10-01")].groupby("pod")["bookings_inr"].sum()
    h2q = targets[(targets["month"] >= "2026-11-01") & (targets["month"] <= "2027-03-01")].groupby("pod")["effective_quota_inr"].sum()
    mm = pd.read_csv(root / "outputs" / "part_c" / "motion_monthly_by_pod.csv")
    m1 = mm[mm["scenario"] == "base"].groupby("pod")["inr"].sum()
    plan = pd.read_csv(root / "outputs" / "part_b" / "plan_on_a_page.csv")
    deals = pd.read_csv(root / "data" / "clean" / "deals.csv", usecols=["pod", "channel", "is_won", "is_excluded", "booking_date", "amount_inr"], parse_dates=["booking_date"])
    w = deals[deals["is_won"] & ~deals["is_excluded"] & (deals["booking_date"] >= C.FY_START)]
    share = w[w["channel"].isin(["LinkedIn", "Outbound Calling"])].groupby("pod")["amount_inr"].sum()
    share = share / share.sum()
    m2m4 = (plan.loc[plan["motion"].str.startswith("M2"), "base_cr"].sum() + plan.loc[plan["motion"].str.startswith("M4"), "base_cr"].sum()) * C.CR
    m3 = plan.loc[plan["motion"].str.startswith("M3"), "base_cr"].sum() * C.CR
    rows = {}
    for p in PODS:
        act = cap.at[p, "active_aes"]
        ex = cap.at[p, "aes_exited_fy27"]
        rows[p] = {
            "target": cap.at[p, "fy27_target"] / C.CR, "booked": cap.at[p, "ytd_bookings"] / C.CR, "aes": act,
            "prod_l": recent[p] / fte_months[p] / C.LAKH,
            "attr": ex / ((act + ex / 2) * 7) if act else 0,
            "wr": wr.at[p, "win_rate_value"], "cycle": cyc.at[p, "median_days"],
            "live": pip.at[p, "live_fy27"] / C.CR, "fc": (fb.at[p, "open_pipeline_nov_mar"] + fb.at[p, "new_pipeline_nov_mar"]) / C.CR,
            "h2q": h2q.get(p, 0) / C.CR,
            "uplift": (m1.get(p, 0) + share.get(p, 0) * m2m4 + (m3 if p == "Enterprise Pod" else 0)) / C.CR,
            "fte_months": fte_months[p],
        }
    hiring = pd.read_csv(root / "data" / "clean" / "hiring_plan.csv", parse_dates=["planned_start_month"])
    return rows, hiring


def build(root: str | Path = ".") -> Path:
    root = Path(root)
    rows, hiring = _inputs(root)
    import json
    head = json.loads((root / "outputs" / "part_a" / "headline.json").read_text())
    pc = json.loads((root / "outputs" / "part_c" / "run_summary.json").read_text())
    wb = Workbook()

    # ------------------------------------------------------------------ README
    ws = wb.active
    ws.title = "README"
    txt = [
        ("Mitigata FY27 Capacity and Target Model", TITLE),
        ("Ties the INR 398 Cr board target to reps, ramp, quota, pipeline coverage and conversion. Snapshot 31-Oct-2026; all money in INR Cr unless stated.", BLACK),
        ("", BLACK),
        ("How to use", BOLD),
        ("1. Change only BLUE cells (inputs). Yellow fill marks the levers most worth testing. Everything in black is a formula.", BLACK),
        ("2. Inputs!B7:L11 come from the cleaned CRM / finance data (see the comments on the header cells for the source of each column).", BLACK),
        ("3. Capacity: what the sales team can book Nov-Mar at today's productivity, after attrition and new-hire ramp.", BLACK),
        ("4. Pipeline_Math: how much pipeline each pod needs, against what it has.", BLACK),
        ("5. Quota: what the reps carry today against what the commit and the board target need.", BLACK),
        ("6. Scenarios: what the board target, the stretch and the commit each require.", BLACK),
        ("", BLACK),
        ("Colour code", BOLD),
        ("Blue text = hardcoded input  |  Black = formula  |  Green = link from another sheet  |  Yellow fill = key assumption", BLACK),
        ("", BLACK),
        ("Example: to test a 10% productivity lift, set Inputs!C15 to 10%. To test faster hiring, change Hiring!E (start month) or Inputs!C19:C22 (probabilities).", BLACK),
        ("7. Desk: bottom-up workload and headcount for the existing-client desk (Part C motion).", BLACK),
    ]
    for i, (t, f) in enumerate(txt, 1):
        c = ws.cell(row=i, column=1, value=t)
        c.font = f
    ws.column_dimensions["A"].width = 150

    # ------------------------------------------------------------------ Inputs
    wi = wb.create_sheet("Inputs")
    wi["A1"], wi["A1"].font = "Inputs (blue = change me)", TITLE
    wi["A3"], wi["A3"].font = "Pod-level inputs", BOLD
    heads = ["Pod", "FY27 target (INR Cr)", "Booked Apr-Oct (INR Cr)", "Active AEs 31-Oct", "Productivity, Aug-Oct (INR L per ramped AE-month)",
             "Monthly AE attrition", "Win rate by value", "Median cycle (days)", "Live pipeline closable in FY27 (INR Cr)",
             "Pipeline-model forecast Nov-Mar (INR Cr)", "H2 quota assigned Nov-Mar (INR Cr)", "GTM plan uplift, base (INR Cr)"]
    srcs = ["", "Annual Plan tab", "Finance Bookings tab (ledger)", "Reps tab, role=AE, status=Active", "Ledger bookings Aug-Oct / ramp-weighted AE-months (Targets.ramp_pct) Aug-Oct",
            "AE exits Apr-Oct / AE-months", "Clean CRM, deals closed Apr-Oct, won value / closed value", "Clean CRM, create to booking",
            "Part A pipeline bridge", "Part A forecast (blocks B+C, base)", "Targets tab after de-duplication, ramp applied", "Part B plan_on_a_page, allocated by pod"]
    _hdr(wi, 6, heads)
    for j, s in enumerate(srcs, 1):
        if s:
            wi.cell(row=6, column=j).comment = Comment(f"Source: {s}", "Model")
    keys = ["target", "booked", "aes", "prod_l", "attr", "wr", "cycle", "live", "fc", "h2q", "uplift"]
    fmts = [CR, CR, INT, NUM, PCT, PCT, INT, CR, CR, CR, CR]
    for i, p in enumerate(PODS):
        r = 7 + i
        wi.cell(row=r, column=1, value=p).font = BLACK
        for j, (k, fm) in enumerate(zip(keys, fmts), 2):
            c = wi.cell(row=r, column=j, value=float(rows[p][k]))
            c.font, c.number_format = BLUE, fm
    wi.cell(row=12, column=1, value="Total").font = BOLD
    for j in [2, 3, 4, 9, 10, 11, 12]:
        L = get_column_letter(j)
        c = wi.cell(row=12, column=j, value=f"=SUM({L}7:{L}11)")
        c.font, c.number_format = BOLD, fmts[j - 2]

    wi["A14"], wi["A14"].font = "Global levers", BOLD
    glob = [("Productivity uplift vs Apr-Oct", 0.0, PCT, True),
            ("Quota over-assignment (sum of quotas / number committed)", 1.15, '0.00"x"', True),
            ("Commit to the board (INR Cr)", float(head["commit_cr"]), CR, True)]
    for i, (lab, v, fm, key) in enumerate(glob):
        r = 15 + i
        wi.cell(row=r, column=1, value=lab).font = BLACK
        c = wi.cell(row=r, column=3, value=v)
        c.font, c.number_format = BLUE, fm
        if key:
            c.fill = YEL
    wi["D17"] = "Stretch (INR Cr)"
    wi["E17"], wi["E17"].font, wi["E17"].number_format, wi["E17"].fill = 350.0, BLUE, CR, YEL
    wi["F17"] = "Board target (INR Cr)"
    wi["G17"], wi["G17"].font, wi["G17"].number_format = "=B12", BLACK, CR
    wi["A18"], wi["A18"].font = "Hire probability by requisition status", BOLD
    probs = [("Offer accepted", 0.9), ("Interviewing", 0.5), ("Open, no pipeline", 0.15), ("On hold", 0.0)]
    for i, (s, v) in enumerate(probs):
        wi.cell(row=19 + i, column=1, value=s).font = BLACK
        c = wi.cell(row=19 + i, column=3, value=v)
        c.font, c.number_format, c.fill = BLUE, PCT, YEL
    wi["A24"], wi["A24"].font = "New-hire ramp (share of full productivity by month in seat)", BOLD
    for i, v in enumerate([0.0, 0.25, 0.5, 0.75, 1.0]):
        wi.cell(row=25, column=2 + i, value=f"Month {i + 1}").font = BOLD
        c = wi.cell(row=26, column=2 + i, value=v)
        c.font, c.number_format = BLUE, PCT
    wi["A26"] = "Ramp (from Hiring Plan definitions)"
    wi["A28"] = "Last-3-month actual bookings run-rate (INR Cr / month, Aug-Oct ledger)"
    wi["C28"], wi["C28"].font, wi["C28"].number_format = 27.75, BLUE, CR
    wi.column_dimensions["A"].width = 46
    for j in range(2, 13):
        wi.column_dimensions[get_column_letter(j)].width = 17

    # ------------------------------------------------------------------ Hiring
    wh = wb.create_sheet("Hiring")
    wh["A1"], wh["A1"].font = "AE requisitions: expected ramped FTE by month", TITLE
    _hdr(wh, 3, ["Req", "Pod", "Status", "Planned start", "Start month # (Nov=1)", "Probability"] + MONTHS)
    for i, r in enumerate(hiring.itertuples(), 4):
        wh.cell(row=i, column=1, value=r.req_id)
        wh.cell(row=i, column=2, value=r.pod)
        wh.cell(row=i, column=3, value=r.status)
        st = r.planned_start_month
        wh.cell(row=i, column=4, value=st.strftime("%b-%y") if pd.notna(st) else "not scheduled")
        mi = (st.year - 2026) * 12 + st.month - 10 if pd.notna(st) else 99
        c = wh.cell(row=i, column=5, value=int(mi))
        c.font = BLUE
        c = wh.cell(row=i, column=6, value=f"=IFERROR(INDEX(Inputs!$C$19:$C$22,MATCH(C{i},Inputs!$A$19:$A$22,0)),0)")
        c.font, c.number_format = GREEN, PCT
        for k in range(5):
            col = 7 + k
            c = wh.cell(row=i, column=col, value=f"=IF({k + 1}>=$E{i},INDEX(Inputs!$B$26:$F$26,1,MIN(5,{k + 1}-$E{i}+1)),0)*$F{i}")
            c.number_format = '0.00'
    last = 3 + len(hiring)
    wh.cell(row=last + 1, column=1, value="Total expected ramped FTE").font = BOLD
    for k in range(5):
        L = get_column_letter(7 + k)
        c = wh.cell(row=last + 1, column=7 + k, value=f"=SUM({L}4:{L}{last})")
        c.font, c.number_format = BOLD, '0.00'
    for j, wdt in enumerate([10, 18, 18, 14, 14, 12] + [10] * 5, 1):
        wh.column_dimensions[get_column_letter(j)].width = wdt

    # ------------------------------------------------------------------ Capacity
    wc = wb.create_sheet("Capacity")
    wc["A1"], wc["A1"].font = "Bookings capacity Nov-Mar at current productivity", TITLE
    blocks = [("Existing AEs (after attrition)", "exist"), ("New hires (expected ramped FTE)", "new"), ("Total ramped FTE", "fte"),
              ("Capacity bookings (INR Cr)", "cap")]
    row = 3
    refs = {}
    for title, key in blocks:
        wc.cell(row=row, column=1, value=title).font = BOLD
        _hdr(wc, row + 1, ["Pod"] + MONTHS + ["Nov-Mar"])
        for i, p in enumerate(PODS):
            r = row + 2 + i
            ir = 7 + i
            wc.cell(row=r, column=1, value=p)
            for k in range(5):
                col = 2 + k
                L = get_column_letter(col)
                if key == "exist":
                    f = f"=Inputs!$D${ir}*(1-Inputs!$F${ir})^{k + 1}"
                elif key == "new":
                    f = f"=SUMIF(Hiring!$B$4:$B${last},$A{r},Hiring!{get_column_letter(7 + k)}$4:{get_column_letter(7 + k)}${last})"
                elif key == "fte":
                    f = f"={L}{refs['exist'] + i}+{L}{refs['new'] + i}"
                else:
                    f = f"={L}{refs['fte'] + i}*Inputs!$E${ir}/100*(1+Inputs!$C$15)"
                c = wc.cell(row=r, column=col, value=f)
                c.number_format = CR if key == "cap" else '0.0'
                if key in ("exist",):
                    c.font = GREEN
            c = wc.cell(row=r, column=7, value=f"=SUM(B{r}:F{r})")
            c.number_format, c.font = (CR if key == "cap" else '0.0'), BOLD
        refs[key] = row + 2
        tr = row + 7
        wc.cell(row=tr, column=1, value="Total").font = BOLD
        for col in range(2, 8):
            L = get_column_letter(col)
            c = wc.cell(row=tr, column=col, value=f"=SUM({L}{row + 2}:{L}{row + 6})")
            c.font, c.number_format = BOLD, (CR if key == "cap" else '0.0')
        row += 10
    wc.cell(row=row, column=1, value="FY27 landing on capacity vs target").font = BOLD
    _hdr(wc, row + 1, ["Pod", "Booked Apr-Oct", "Capacity Nov-Mar", "Landing on capacity", "Landing on pipeline model",
                       "FY27 target", "Gap: capacity view", "Productivity lift needed to hit target"])
    for i, p in enumerate(PODS + ["Total"]):
        r = row + 2 + i
        ir = 7 + i if p != "Total" else 12
        cr = refs["cap"] + i if p != "Total" else refs["cap"] + 5
        fr = refs["fte"] + i if p != "Total" else refs["fte"] + 5
        wc.cell(row=r, column=1, value=p).font = BOLD if p == "Total" else BLACK
        vals = [f"=Inputs!C{ir}", f"=G{cr}", f"=B{r}+C{r}", f"=Inputs!C{ir}+Inputs!J{ir}", f"=Inputs!B{ir}", f"=D{r}-F{r}"]
        for j, v in enumerate(vals, 2):
            c = wc.cell(row=r, column=j, value=v)
            c.number_format = CR
        if p != "Total":
            c = wc.cell(row=r, column=8, value=f"=IFERROR((F{r}-B{r})/(G{fr}*Inputs!E{ir}/100)-1,0)")
        else:
            c = wc.cell(row=r, column=8, value=f"=IFERROR((F{r}-B{r})/C{r}*(1+Inputs!$C$15)-1,0)")
        c.number_format = PCT
    cap_sum_row = row + 2
    wc.column_dimensions["A"].width = 34
    for j in range(2, 9):
        wc.column_dimensions[get_column_letter(j)].width = 16

    # ------------------------------------------------------------------ Pipeline_Math
    wp = wb.create_sheet("Pipeline_Math")
    wp["A1"], wp["A1"].font = "Pipeline needed vs pipeline held (31-Oct)", TITLE
    _hdr(wp, 3, ["Pod", "Still to book for target", "Win rate by value", "Pipeline needed (closable by Mar)", "Live pipeline closable in FY27",
                 "Coverage of remaining target", "New pipeline to create", "Median cycle (days)", "Last date to create a deal that can close by 31-Mar"])
    for i, p in enumerate(PODS + ["Total"]):
        r = 4 + i
        ir = 7 + i if p != "Total" else 12
        wp.cell(row=r, column=1, value=p).font = BOLD if p == "Total" else BLACK
        if p == "Total":
            f = ["=SUM(B4:B8)", "=IFERROR(B9/D9,0)", "=SUM(D4:D8)", "=SUM(E4:E8)", "=IFERROR(E9/B9,0)", "=SUM(G4:G8)", "", ""]
        else:
            f = [f"=MAX(0,Inputs!B{ir}-Inputs!C{ir})", f"=Inputs!G{ir}", f"=IFERROR(B{r}/C{r},0)", f"=Inputs!I{ir}",
                 f"=IFERROR(E{r}/B{r},0)", f"=MAX(0,D{r}-E{r})", f"=Inputs!H{ir}", f"=DATE(2027,3,31)-H{r}"]
        for j, v in enumerate(f, 2):
            c = wp.cell(row=r, column=j, value=v)
            c.number_format = [CR, PCT, CR, CR, '0.00"x"', CR, INT, "dd-mmm-yy"][j - 2]
    wp["A11"] = "Read: coverage below 1/win-rate means the pod cannot reach target from today's pipeline even at its normal win rate; the new pipeline must also be created before the date in column I."
    wp["A11"].font = Font(name=F, italic=True)
    wp.column_dimensions["A"].width = 20
    for j in range(2, 10):
        wp.column_dimensions[get_column_letter(j)].width = 18

    # ------------------------------------------------------------------ Quota
    wq = wb.create_sheet("Quota")
    wq["A1"], wq["A1"].font = "Quota: what reps carry vs what the number needs (Nov-Mar)", TITLE
    _hdr(wq, 3, ["Pod", "Remaining to board target", "H2 quota assigned today", "Quota as % of remaining target",
                 "Pod commit (booked + pipeline model + plan)", "Remaining to pod commit", "Recommended H2 quota (x over-assignment)",
                 "Change vs today", "Recommended quota per ramped AE-month (INR L)"])
    for i, p in enumerate(PODS + ["Total"]):
        r = 4 + i
        ir = 7 + i if p != "Total" else 12
        fr = refs["fte"] + i if p != "Total" else refs["fte"] + 5
        wq.cell(row=r, column=1, value=p).font = BOLD if p == "Total" else BLACK
        f = [f"=MAX(0,Inputs!B{ir}-Inputs!C{ir})" if p != "Total" else "=SUM(B4:B8)",
             f"=Inputs!K{ir}", f"=IFERROR(C{r}/B{r},0)",
             f"=Inputs!C{ir}+Inputs!J{ir}+Inputs!L{ir}" if p != "Total" else "=SUM(E4:E8)",
             f"=E{r}-Inputs!C{ir}", f"=F{r}*Inputs!$C$16", f"=G{r}-C{r}", f"=IFERROR(G{r}/Capacity!G{fr}*100,0)"]
        for j, v in enumerate(f, 2):
            c = wq.cell(row=r, column=j, value=v)
            c.number_format = [CR, CR, PCT, CR, CR, CR, CR, NUM][j - 2]
    wq["A11"] = "Quota is set on the commit plan, over-assigned so the sum of quotas exceeds the commit; the board target is not used for quota because the pipeline and capacity cannot support it."
    wq["A11"].font = Font(name=F, italic=True)
    wq.column_dimensions["A"].width = 20
    for j in range(2, 10):
        wq.column_dimensions[get_column_letter(j)].width = 19

    # ------------------------------------------------------------------ Scenarios
    wsn = wb.create_sheet("Scenarios")
    wsn["A1"], wsn["A1"].font = "What each number requires", TITLE
    _hdr(wsn, 3, ["Scenario", "FY27 number (INR Cr)", "Still to book Nov-Mar", "Needed per month", "x last-3-month run-rate",
                  "Pipeline model + plan delivers Nov-Mar", "Shortfall vs model + plan", "Productivity lift needed on capacity",
                  "Extra fully-ramped AEs needed from 1-Nov (at avg productivity)"])
    scen = [("Board target", "=Inputs!G17"), ("Stretch", "=Inputs!E17"), ("Commit", "=Inputs!C17")]
    for i, (n, ref) in enumerate(scen):
        r = 4 + i
        wsn.cell(row=r, column=1, value=n).font = BOLD
        f = [ref, f"=B{r}-Inputs!$C$12", f"=C{r}/5", f"=D{r}/Inputs!$C$28", "=Inputs!$J$12+Inputs!$L$12",
             f"=MAX(0,C{r}-F{r})", f"=IFERROR(C{r}/Capacity!$C${cap_sum_row + 5}*(1+Inputs!$C$15)-1,0)",
             f"=IFERROR(MAX(0,C{r}-Capacity!$C${cap_sum_row + 5})/(5*SUMPRODUCT(Inputs!$E$7:$E$11,Inputs!$D$7:$D$11)/Inputs!$D$12/100),0)"]
        for j, v in enumerate(f, 2):
            c = wsn.cell(row=r, column=j, value=v)
            c.number_format = [CR, CR, CR, '0.00"x"', CR, CR, PCT, '#,##0'][j - 2]
            if j == 2:
                c.font = GREEN
    wsn["A8"] = "Read: the board target needs about 1.6x the recent monthly run-rate for five straight months; no hiring plan can deliver that inside FY27 because new AEs carry 0-25% of quota in their first two months."
    wsn["A8"].font = Font(name=F, italic=True)
    wsn.column_dimensions["A"].width = 16
    for j in range(2, 10):
        wsn.column_dimensions[get_column_letter(j)].width = 18


    # ------------------------------------------------------------------ Desk (existing-client motion workload)
    from .motion import economics as E
    wd = wb.create_sheet("Desk")
    wd["A1"], wd["A1"].font = "Existing-client desk: workload and headcount", TITLE
    wd["A2"] = "Minutes and hours are assumptions (blue). Conversion and value inputs come from the Part C run. Timing is simplified here; the Python model in motion/economics.py schedules accounts week by week."
    wd["A2"].font = Font(name=F, italic=True)
    _hdr(wd, 4, ["Desk task per account", "Minutes"])
    r0 = 5
    for i, (task, mins) in enumerate(E.DESK_TASKS.items()):
        wd.cell(row=r0 + i, column=1, value=task)
        c = wd.cell(row=r0 + i, column=2, value=mins)
        c.font = BLUE
    rt = r0 + len(E.DESK_TASKS)
    wd.cell(row=rt, column=1, value="Desk hours per account").font = BOLD
    wd.cell(row=rt, column=2, value=f"=SUM(B{r0}:B{rt - 1})/60").number_format = "0.00"
    p = rt + 2
    inputs = [("Hours per week", E.HOURS_PER_WEEK, NUM), ("Leave, holidays, training", E.LEAVE_AND_TRAINING, PCT),
              ("Internal meetings and admin", E.INTERNAL_OVERHEAD, PCT), ("Weeks of outreach (2 Nov - 26 Feb)", 17, INT),
              ("Ramp weeks at 50%", E.RAMP_WEEKS_AT_HALF, INT), ("Desk FTE", 4, INT), ("Eligible CRQ clients", pc["clients_scored"], INT),
              ("Reach rate", E.FUNNEL["base"]["reach"], PCT), ("Meeting rate of reached", E.FUNNEL["base"]["meeting"], PCT),
              ("Opportunity rate of meetings", E.FUNNEL["base"]["opportunity"], PCT),
              ("Average win rate (Part C, plays x channel lift)", pc["motion_base"]["avg_win_rate"], PCT),
              ("Average lead-SKU value (INR lakh)", pc["motion_base"]["avg_booking_value_inr"] / 1e5, NUM),
              ("Incrementality", E.FUNNEL["base"]["incremental"], PCT),
              ("Share closing by 31 Mar (Part C, 4 FTE)", pc["motion_base"]["share_closing_by_31_mar"], PCT),
              ("AE minutes per meeting (prep + meeting + follow-up)", E.AE_MIN_PER_MEETING, INT)]
    _hdr(wd, p, ["Input", "Value"])
    ref = {}
    for i, (lab, v, fm) in enumerate(inputs):
        r = p + 1 + i
        wd.cell(row=r, column=1, value=lab)
        c = wd.cell(row=r, column=2, value=float(v))
        c.font, c.number_format = BLUE, fm
        if lab in ("Desk FTE", "Reach rate", "Incrementality"):
            c.fill = YEL
        ref[lab] = f"$B${r}"
    o = p + len(inputs) + 3
    _hdr(wd, o, ["Output", "Value"])
    outs = [("Productive hours per FTE per week", f"={ref['Hours per week']}*(1-{ref['Leave, holidays, training']})*(1-{ref['Internal meetings and admin']})", NUM),
            ("Accounts one FTE can work per week", f"=B{o + 1}/$B${rt}", NUM),
            ("Account capacity over the outreach window", f"={ref['Desk FTE']}*B{o + 2}*({ref['Weeks of outreach (2 Nov - 26 Feb)']}-{ref['Ramp weeks at 50%']}*0.5)", INT),
            ("Accounts worked (capped by eligible clients)", f"=MIN(B{o + 3},{ref['Eligible CRQ clients']})", INT),
            ("Desk hours used", f"=B{o + 4}*$B${rt}", INT),
            ("Reached", f"=B{o + 4}*{ref['Reach rate']}", INT),
            ("Meetings", f"=B{o + 6}*{ref['Meeting rate of reached']}", INT),
            ("Opportunities", f"=B{o + 7}*{ref['Opportunity rate of meetings']}", INT),
            ("Expected wins", f"=B{o + 8}*{ref['Average win rate (Part C, plays x channel lift)']}", INT),
            ("Incremental bookings closing by 31 Mar (INR Cr)", f"=B{o + 9}*{ref['Average lead-SKU value (INR lakh)']}/100*{ref['Incrementality']}*{ref['Share closing by 31 Mar (Part C, 4 FTE)']}", CR),
            ("FTE needed to work every eligible client in the window", f"={ref['Eligible CRQ clients']}/(B{o + 2}*({ref['Weeks of outreach (2 Nov - 26 Feb)']}-{ref['Ramp weeks at 50%']}*0.5))", '0.0'),
            ("AE hours spent in meetings (spread across account owners)", f"=B{o + 7}*{ref['AE minutes per meeting (prep + meeting + follow-up)']}/60", INT),
            ("Bookings per desk FTE (INR Cr)", f"=B{o + 10}/{ref['Desk FTE']}", CR)]
    for i, (lab, fml, fm) in enumerate(outs):
        wd.cell(row=o + 1 + i, column=1, value=lab)
        c = wd.cell(row=o + 1 + i, column=2, value=fml)
        c.number_format = fm
    wd.cell(row=o + len(outs) + 2, column=1, value="Read: once every eligible client is covered, more desk FTE only moves first touches earlier; bookings rise a little through timing, not volume (Part C desk_fte_scenarios.csv).").font = Font(name=F, italic=True)
    wd.column_dimensions["A"].width = 62
    wd.column_dimensions["B"].width = 14
    for s in wb.worksheets:
        for row_ in s.iter_rows():
            for c in row_:
                if c.font is None or c.font.name != F:
                    c.font = Font(name=F, bold=c.font.bold if c.font else False, color=c.font.color if c.font else None,
                                  italic=c.font.italic if c.font else False, size=c.font.size if c.font else 11)
    out = root / "outputs" / "Capacity_and_Target_Model.xlsx"
    wb.save(out)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    print(build(ap.parse_args().root))
