# Mitigata Founder's Office Assignment: Revenue Operations & AI GTM Engineering

A pipeline that turns a raw CRM + finance export into a forecast the board can check, a GTM plan a sales team can run, and one motion executed on the data. One command rebuilds every number, list, script, workbook and PDF.

## 1. Business problem

The board-approved FY27 bookings target is INR 398 Cr. With seven months gone (snapshot 31 Oct 2026), the CEO asked: where will the year land, why can't the CRM answer that, and what do we change? The raw CRM overstates pipeline about 1.9x, understates bookings by INR 8 Cr, and mixes currencies, GST and typing errors, so any number read straight off it is wrong.

| | Raw CRM | Stood behind |
|---|---|---|
| Bookings Apr-Oct | INR 165.1 Cr | **INR 173.1 Cr** (finance ledger; cleaned CRM matches it within INR 0.19 Cr) |
| Open pipeline, 31 Oct | INR 441.6 Cr | **INR 236.7 Cr live**, INR 203.8 Cr closable by 31 Mar |
| Win rate | 39% | **32%** (won / won + lost + cold) |
| FY27 forecast | n/a | **INR 334.5 Cr** (scenario range 307.8-350.5) |
| Plan-adjusted | | INR 345.4 Cr (four motions, +INR 10.8 Cr) |
| Commit / stretch | | **INR 315 Cr / INR 350 Cr** |

## 2. System architecture

```
raw .xlsx --> schema check --> clean.py --> data/clean/ (+ dq_log)
                                   |
        +--------------------------+----------------------------+
        |                          |                            |
   analysis.py                forecast.py                motion/ (Part C)
   bridges, state of          blocks A+B+C,              plays -> validation ->
   the business               back-test calibration      score -> queue + holdout ->
        |                          |                     outreach -> economics
   diagnosis.py               reconcile.py                      |
        |                     sensitivities,             plan.py (Part B motions,
        |                     plan / stretch,            new-logo lists, funnels)
        |                     capacity vs pipeline              |
        +------------+-------------+--------------+-------------+
                     |                            |
              capacity_model.py            report/ (deck.py, docs.py)
              Capacity_and_Target_Model.xlsx     deliverables/*.pdf
```

| Module | Role |
|---|---|
| `config.py` | every mapping, threshold and date in one place |
| `clean.py` | schema validation, cleaning, dedupe, FX, exclusions, hygiene flags, data-quality log |
| `analysis.py` | bookings and pipeline bridges, win rate, cycle, collections |
| `forecast.py` | three-block forecast and back-tests |
| `reconcile.py` | forecast explainer, sensitivities, forecast -> plan -> stretch, capacity vs pipeline |
| `diagnosis.py` | evidence tables behind the findings |
| `plan.py` | motion sizing, funnels, new-logo target lists |
| `capacity_model.py` | formula-driven workbook (Inputs, Hiring, Capacity, Pipeline_Math, Quota, Scenarios, Desk) |
| `motion/` | Part C: `plays.py`, `validation.py`, `scoring.py`, `signals.py`, `outreach.py`, `economics.py`, `llm.py`, `run.py` |
| `report/` | deck and document builders (HTML -> PDF via Edge / Chrome) |

## 3. Input datasets

The 24-tab assignment workbook in `data/raw/` (git-ignored; confidential). `clean.py::REQUIRED_COLUMNS` lists every tab and column used. The run stops with a clear error (exit code 2) if a tab or column is missing, a tab is empty, or a currency has no FX rate. See `data/README.md`.

## 4. Data cleaning

55 rules, each logged with the rows and INR it touched (`outputs/part_a/data_quality_log.csv`). Rows are flagged, never silently dropped.

- **Deal value:** line items, list x (1 - discount), ex-tax. GST-inclusive, lakh-typed, extra-zero and placeholder amounts are detected by a unit-tested rule.
- **Booking date:** the Closed Won entry in stage history.
- **Pod credit:** follows the deal owner's pod, which matches the finance ledger.
- **Deduplication:** accounts on domain; deals on account + SKU + value within 30 days; invoices; quota rows.
- **Exclusions:** test accounts, shell records, future-dated rows, junk leads.
- **Stale deal:** at least two of these hold: the close date has passed, there has been no activity in 45 days, or the deal has sat in its stage longer than 90% of eventual winners.

## 5. Scoring methodology (Part C)

- **Who to call first:** a rule-based account score of 0-7 points. Buying from two or more pillars scores 2; an IR retainer, a cyber policy, Enterprise segment, more than 180 days as a client, and a CRQ score of 60 or more score 1 each.
- **Why not the model:** the rule was compared out of time with random order, a play-based score and a logistic model. The model's AUC of 0.63 fell to 0.57 when re-trained strictly on outcomes observed before the test date. That equals the rule, and the rule's top clients book more. The model is kept as a challenger. Results are in `outputs/part_c/validation_*.csv`.
- **Priority** = account score x play win rate x typical value of the lead SKU x 1.25 if the cyber policy renews within 4 months.

## 6. SKU recommendation logic

A play is a CRQ trigger plus the SKU it leads with. Win rates are measured on about 1,170 closed existing-client deals created after the CRQ (`play_evidence.csv`):

| Play | Lead SKU | Win rate | Deals |
|---|---|---|---|
| Under-insured | `cyber_excess` | 51% | 35 |
| Regulator named | that regulator's framework | 45% | 133 |
| Expansion inside an owned pillar | best-converting SKU not yet owned | 41% | 284 |

Only plays with 30 or more deals can lead. Gaps that are only an absence (no insurance, no IR retainer, stale VAPT, no SOC, no certificate) won 3 of 140 pitches and are listed as "do not lead with". SKUs come from the Products catalogue. Skipped: SKUs the client already owns, SKUs with an open deal, and SKUs lost in the last 120 days.

## 7. Outreach generation

Each account gets a call script and a three-step LinkedIn sequence, built by a template engine from that account's own data (CRQ answers, owned products, owner, industry peers). Validators reject any asset with a connection note over 300 characters, any mention of email, or an unfilled slot. An optional LLM tone rewrite (`--llm`) is implemented but **was not executed** for the submitted assets. A rewrite is rejected if it introduces any number not in the template text.

## 8. Validation

- **Bookings:** the cleaned CRM reproduces the ledger within 0.1%. Both bridges sum exactly (tested).
- **Forecast:** back-tested at 7 earlier month-ends for open pipeline and 3 for new pipeline. The low-high band is a scenario range, not a confidence interval. Sensitivities are in `forecast_sensitivity.csv`.
- **Capacity vs pipeline:** the pipeline forecast implies INR 25.4 lakh per ramped AE-month, against a best month so far of INR 25.1 lakh. That gap is why the commit is below the forecast (`capacity_productivity_history.csv`).
- **Ranking:** compared against random, rule-based and play-based ranking, with leakage checks, calibration and business metrics by quintile.
- **Incrementality:** a seeded, stratified wait-list holdout of 138 accounts is built into the queue (`holdout_design.csv`).

## 9. Run it

```bash
pip install -r requirements.txt          # Python 3.12, pinned versions
python run.py --input data/raw/Mitigata_Founders_Office_Assignment_Dataset.xlsx
python tests/run_tests.py                # or: python -m pytest -q
```

Options: `--out-dir <folder>` (default `.`), `--no-reports` (skip the PDFs; about 50 s), `--llm` (needs the `anthropic` package and credentials). The PDF step needs Microsoft Edge or Google Chrome installed. On Windows with Excel, formula values in the workbook are cached automatically; elsewhere Excel computes them on open.

This was tested by cloning the repository into an empty folder, creating a fresh virtual environment, installing `requirements.txt` and running the commands above.

## 10. Generated outputs

| Folder | Contents |
|---|---|
| `data/clean/` | cleaned tables, `dq_log.csv` |
| `outputs/part_a/` | bridges, state of the business, forecast blocks, back-tests, sensitivities, reconciliation, capacity views, diagnosis evidence, `headline.json` |
| `outputs/part_b/` | plan on a page, funnels (M2-M4), overlap checks, three ranked target lists, Enterprise desk deals, orphaned deals |
| `outputs/part_c/` | target list (queue, waves, holdout), validation, play evidence, outreach (top 20), desk workload and FTE scenarios, motion sizing, holdout design, weekly scorecard, `run_summary.json` |
| `outputs/Capacity_and_Target_Model.xlsx` | editable capacity, quota, scenario and desk model |
| `deliverables/` | Part A deck, Part B plan, Part C rationale (PDF + HTML) |

Outputs and PDFs are derived from the confidential dataset and are not committed. They are shared in the submission zip.

## 11. Model assumptions (all also stated where used)

| Assumption | Value | Where |
|---|---|---|
| Existing-client funnel: reach / meeting / opportunity | 60% / 55% / 70% (low 50/45/60, high 70/60/75) | `motion/economics.py` |
| Share of the existing-client channel lift applied to play win rates | 50% (low 0, high 100%) | same |
| Incrementality haircut | 25%, bracketed by data at about 2-47% overlap | `reconcile.overlap_checks` |
| Desk workload | 62 min per account; 25.5 productive h per FTE-week | `motion/economics.py`, workbook Desk tab |
| LinkedIn SLA effect credited to speed | 50% of the measured conversion gap | `plan.py` |
| Enterprise deal desk uplift | +5 pts win probability (low 2, high 8), calibrated | `plan.py` |
| Outbound refocus | INR -0.5 to +1.5 Cr (judgement) | `run_all.py` |
| Hire odds by requisition status | 90 / 50 / 15 / 0% | workbook Inputs |
| Commit rule | capacity view with the productivity trend + motions at their low case, rounded down to 5 | `run_all.py` |

## 12. Cost per run

| | Value |
|---|---|
| Deterministic run | about 50 s; about 70 s with PDFs (measured); INR 0 marginal |
| LLM (not executed) | about 19.5k input / 23.4k output tokens for 20 accounts |
| on `claude-opus-5-5` | about USD 0.55 per run, or USD 2.4 a month at weekly runs |
| on `claude-haiku-5-5` | about USD 0.01 per run |

Prices are Anthropic list prices at the time of writing, and these are estimates, not measured usage. Details are in the Part C document, section 6.

## 12a. What is executed, what is not

| Status | Items |
|---|---|
| **Implemented and executed** | cleaning, forecast, reconciliations, ranking validation, scoring, queue and holdout, call-note signals, outreach templates and validators, workbook, PDFs |
| **Implemented, not executed** | LLM tone rewrite (`--llm`) |
| **Proposed** | LLM extraction for unmatched call notes; CRM write-back of the queue and alerts |

## 13. Known limitations

- The CRM logs activity only on existing deals, so meetings per 100 accounts and outreach hours per opportunity cannot be measured historically. They are week-1 KPIs.
- The ranking AUC is about 0.57: useful for ordering a queue, not for predicting individual accounts.
- The new-logo list scoring is weak (AUC 0.54-0.56). Those lists lean on why-now signals.
- The forecast is most sensitive to timing: cycles 15 days longer cost about INR 16.5 Cr.
- The holdout can detect about a 12-point lift in opportunity creation, not a bookings lift inside FY27.
- M4 (outbound refocus) is sized by judgement; there is no dial-level history.

No company or person in the workbook was contacted.
