# Correction log: revised submission

Each entry says what changed, why, and whether a headline number moved. All figures were recalculated from the dataset with the code in this repository (`python run.py`).

## Headline numbers

| Number | Before | After | Changed? |
|---|---|---|---|
| Base forecast | INR 334.5 Cr | INR 334.5 Cr | No |
| Low / high scenario | 307.8 / 350.5 | 307.8 / 350.5 | No (now labelled a scenario range, not a confidence interval) |
| **Commit to the board** | **INR 335 Cr** | **INR 315 Cr** (313.3 capacity-with-trend + 3.6 plan low case = 316.8, rounded down) | **Yes** |
| Stretch | INR 350 Cr | INR 350 Cr | No (now reconciled line by line) |
| M1 existing-client motion | INR 7.9 Cr | INR 8.1 Cr | Yes |
| M2 LinkedIn speed-to-lead | INR 1.4 Cr | INR 1.4 Cr | No |
| M3 Enterprise deal desk | INR 1.1 Cr | INR 0.8 Cr | Yes |
| M4 outbound refocus | INR 0.5 Cr | INR 0.5 Cr | No (now labelled an assumption) |
| Total motions | INR 10.9 Cr | INR 10.8 Cr | Yes (rounding level) |
| Plan-adjusted forecast | INR 345.4 Cr | INR 345.4 Cr | No |
| Existing-client desk size | 8 people | 4 people | Yes |
| Ranking AUC quoted | 0.63 (model) | 0.57 (rule; model 0.57 when re-trained strictly) | Yes |

## Changes and reasons

1. **Commit lowered from INR 335 Cr to INR 315 Cr.**
   - *Why:* the capacity-vs-pipeline check shows the INR 334.5 Cr forecast needs INR 25.4 lakh per ramped AE-month from November to March. No month so far reached that; the best was INR 25.1 lakh (Aug 2026), and Aug-Oct averaged INR 22.4 lakh. Capacity supports INR 305.7 Cr at flat productivity and INR 313.3 Cr if the 13-month productivity trend continues. A commit equal to a central forecast that needs record productivity is not a commitment.
   - *New rule:* capacity-with-trend + motions at their low case, rounded down to the nearest 5.
   - *The forecast itself is unchanged.*
2. **Forecast -> plan -> stretch reconciliation added** (deck slide 11, Part B section 1, `reconciliation_forecast_plan_stretch.csv`).
   - It shows actual, forecast, expected incremental and stretch lines separately.
   - The stretch's last INR 4.6 Cr requires pre-PO conversion at 0.784 of the model (average 0.733); that happened in 1 of 7 back-tests.
   - Overlap between motions and the forecast was checked: same-SKU organic purchase rate 0.3%, same-pillar 5.8%. That brackets the 25% incrementality haircut at about 2-47% overlap.
3. **Enterprise deal desk (M3) re-calibrated from INR 1.06 Cr to INR 0.77 Cr.**
   - *Why:* the +5-point uplift was applied to raw model probabilities without the forecast's own back-test calibration (0.733). Applying it keeps M3 consistent with block B and avoids overstating it.
4. **Forecast methodology expanded.**
   - Block B is now broken out by stage; block C shows creation history, reference windows, growth factors and calibration (deck A5).
   - One-at-a-time sensitivities added, re-running blocks B and C: new pipeline -10 / -20%, win rates -10%, cycles +15 / +30 days, deal size -10%, Enterprise +5 pts, best back-test conversion.
   - Finding: timing is the largest sensitivity (+15 days costs INR 16.5 Cr).
5. **Capacity view vs pipeline view explained** (deck slide 8 and A6, Part B 2.1). The two numbers are not forced to match.
6. **Existing-client ranking switched from the logistic model to a rule-based score.**
   - *Why:* the model was compared out of time with random order, a rule and a play-based score.
     - Its 0.63 AUC was flattered by training labels that ran past the test date; re-trained strictly it scores 0.567, and 0.572 on clients it never saw.
     - The rule scores 0.566, and its top 20% book INR 4.9 lakh per client against INR 4.2 lakh for the model.
     - The brief asks for the simpler method when performance is comparable, so the rule now ranks the list and the model is a challenger.
   - Added: precision and recall at the top 10% and 20%, lift, quintile tables (conversion, opportunities, pipeline and bookings per client), calibration, Brier score and a leakage checklist (`validation_*.csv`).
7. **Existing-client motion re-sized with a bottom-up workload model.**
   - *Why:* the earlier "about 8 people" was not derived.
   - At 62 desk minutes per account and 25.5 productive hours per FTE-week, 900 accounts in 12 weeks needs 3.3 FTE; 4 FTE reach all 1,528 eligible clients by 22 Feb.
   - FTE scenarios (4 / 8 / 12) give INR 8.1 / 9.0 / 9.2 Cr. The motion is demand-limited, so extra people only pull first touches earlier.
   - The plan now uses 4 people, all eligible clients and 4 waves, replacing 900 accounts in 3 waves. That is why M1 moved from 7.9 to 8.1.
   - The original example funnel (900 -> 540 -> 297 -> 208) matches the model's rate of 0.231 opportunities per account.
8. **Wait-list holdout built into the queue.**
   - 138 Wave 1-2 accounts, seeded and stratified by pod, are deferred to the end of the queue.
   - Minimum detectable lift: about 12 points in opportunity creation (80% power) against about 23 expected. Bookings lift is read in Q1 FY28.
   - The holdout's timing cost is included in M1.
9. **Funnels for every motion.**
   - M1: accounts, reach, meetings, opportunities, proposals (69% from stage history), wins, value, incrementality, timing.
   - M2: leads -> conversions -> credited extra deals -> wins -> bookings.
   - M3: deals, value already in the forecast, uplift.
   - M4: list-level economics, labelled an assumption because there is no dial history.
10. **Playbooks.** Added the stage control table (Target -> Closed Won, plus Disqualify and Nurture, with exit criteria, required CRM evidence and owners), eight qualification areas, and objection handling for insurance, security, compliance and consultancy with no product promises.
11. **Governance.** Each rule now has its enforcement mechanism, plus forecast submission deadlines, a Friday data-quality audit, monthly ledger reconciliation and a RACI across founder, RevOps, pod managers, SDRs, AEs and finance.
12. **30/60/90 plan.** Focus, weekly metrics and governance work per window. Stop / fix / scale thresholds are now derived from data:
    - single-call connect rate 43%;
    - half the base meeting rate;
    - population cross-sell win rate 39%;
    - the lower 95% bound of the existing-client win rate;
    - the holdout's minimum detectable lift.
13. **Reproducibility.**
    - One command: `run.py --input --out-dir`.
    - Input schema validation with clear errors and exit code 2.
    - Pinned `requirements.txt`, `data/README.md`.
    - Unit tests on critical transformations (amount rules, dates, mappings, schema, CRQ triggers, validators, workload) alongside the output tests; 16 tests in total, run with `tests/run_tests.py`.
    - The amount-repair rule was moved into a pure, tested function.
    - Tested from a fresh clone in a new virtual environment.
14. **Workbook.** New Desk tab (editable workload, FTE, funnel). The commit input is now written from the pipeline (INR 315 Cr) rather than typed.
15. **Status labels.** The LLM tone rewrite is labelled "implemented, not executed"; LLM note extraction and CRM write-back are "proposed". The cost table states estimates, list prices, per-account and monthly cost.
16. **Wording.** Slide titles are now conclusions. "10 SDRs" became "4". The cumulative chart shows the forecast to one decimal (334.5) so it cannot be confused with the old commit.

## Final-review edits

17. **Slide 1** now shows the full hierarchy as a ladder: low case 307.8, commit 315, forecast 334.5, plan 345.4, stretch 350, board target 398. Each rung carries one-line meaning; the commit rung shows its arithmetic (313.3 + 3.6 = 316.8, rounded down to 315). Slide 11 shows the same calculation.
18. **Holdout statistics re-verified and corrected.**
    - The minimum detectable effect formula ((1.96 + 0.84) x SE with SE = sqrt(p(1-p)(1/nt + 1/nc)); 692 treated, 138 holdout) was right: 12.4 points for "any new deal".
    - The *expected* lift was overstated. It said about 23 points, which ignored that about 34% of clients open a deal anyway. The corrected expectation is 23.1% x (1 - 33.9%) = 15.3 points (power 93%).
    - Added a primary metric with a lower background rate: a deal opened in the lead SKU's pillar within 84 days (holdout rate 10.8%). Its minimum detectable lift is 8.1 points against 20.6 expected, giving near-full power.
    - Won deals are at the edge (80% power). The scale threshold now uses the primary metric's minimum detectable lift (8 points). No headline number changed.
19. **The 25% incrementality haircut** is now called a judgment everywhere it appears, with the data bracket (2-47% overlap) beside it and a note that the holdout will replace it with a measured value.
20. **M4** is labelled "Assumed incremental (judgment)" in the reconciliation and "Low: assumed contribution" on the plan page, and the note says there is no dial-level history.
21. **GitHub reproducibility re-verified.** The pushed repository was cloned from GitHub, not from the local copy, into an empty folder and run in a fresh virtual environment with the pinned requirements. It produced identical headline numbers and all tests passed.

## Checked and unchanged

- **Forecast and reconciliations:** base, low and high forecasts; the bookings and pipeline bridges, which still sum exactly; the ledger reconciliation (0.1%).
- **Plan pieces:** M2 sizing; target lists for LinkedIn and outbound; data-quality rules.
- **Guardrails:** no email anywhere; no contact with any company or person in the workbook.
