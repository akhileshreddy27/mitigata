# Mitigata Founder's Office Assignment: Revenue Operations & AI GTM Engineering

Where FY27 will land against the INR 398 Cr bookings target, why the CRM can't answer that today, and what to change. Everything below is built from the CRM and finance extract as of 31 Oct 2026 by one command, and reruns on a fresh export with no manual fixes.

## Deliverables

The deliverables and outputs are generated from the confidential dataset, so they are **not committed**. They are in the submission zip, and `build_all` regenerates them into `deliverables/` and `outputs/` from the raw workbook.

| Part | File (after a build) | What it is |
|---|---|---|
| A | `deliverables/Part_A_Board_Deck.pdf` | Board deck: 12 slides + 4 appendix slides |
| B | `deliverables/Part_B_GTM_Plan.pdf` | GTM plan and execution guides (motions, lists, playbooks, governance, 30/60/90) |
| B | `outputs/Capacity_and_Target_Model.xlsx` | Capacity and target model; blue cells are editable inputs, everything else is a formula |
| B | `outputs/part_b/target_list_*.csv` | Ranked target lists for existing clients, LinkedIn and outbound calling |
| C | `deliverables/Part_C_Executed_Motion.pdf` | Written rationale for the executed motion |
| C | `outputs/part_c/` | The motion run on the data: scored list (900 accounts in 3 waves), outreach assets for the top 20, validation, sizing, weekly scorecard |

## Headline numbers

| | Raw CRM | What I stand behind |
|---|---|---|
| Bookings Apr-Oct | INR 165.1 Cr | **INR 173.1 Cr** (finance ledger; the cleaned CRM reproduces it to within INR 0.19 Cr) |
| Open pipeline, 31 Oct | INR 441.6 Cr | **INR 236.7 Cr live**; INR 203.8 Cr can close by 31 Mar |
| Win rate | 39% | **32%** (won / won + lost + cold) |
| FY27 landing | n/a | **INR 334.5 Cr** (range 307.8-350.5), back-tested at 7 earlier month-ends |
| Plan motions | | +INR 10.9 Cr (range 3.6-20.0) |
| Recommendation | | Commit INR 335 Cr, stretch INR 350 Cr, re-base 398 and carry Enterprise into FY28 |

## Run it

```bash
pip install -r requirements.txt
pip install -e .
# put the workbook in data/raw/ (not committed: confidential)
python -m mitigata.build_all --raw data/raw/Mitigata_Founders_Office_Assignment_Dataset.xlsx
python -m pytest -q
```

`build_all` runs everything (about 3 minutes on a laptop). The pieces can be run on their own:

| Command | Output |
|---|---|
| `python -m mitigata.clean --raw <xlsx> --out data/clean` | Cleaned tables + data-quality log |
| `python -m mitigata.run_all --raw <xlsx>` | Parts A/B/C analysis outputs in `outputs/` |
| `python -m mitigata.motion.run --raw <xlsx>` | Part C only |
| `python -m mitigata.capacity_model` | The capacity workbook |
| `python -m mitigata.report.deck` / `report.docs` | The PDFs (needs Edge or Chrome on the machine) |

Optional: `--llm` rewrites the outreach copy for tone with the Claude API (`anthropic` package and credentials needed; model set by `MITIGATA_LLM_MODEL`, default `claude-opus-5-5`). The submitted assets were generated without it.

## Repository layout

```
src/mitigata/
  config.py          every business rule and mapping in one place
  clean.py           raw export -> cleaned layer (dedupe, normalise, FX, exclusions, hygiene flags, DQ log)
  analysis.py        state of the business, bookings and pipeline bridges, win rate, cycle, collections
  forecast.py        three-block forecast (booked + open pipeline + new pipeline) with back-test calibration
  diagnosis.py       evidence tables behind the findings, each with its sample size
  plan.py            motion sizing and new-logo target lists
  capacity_model.py  formula-driven capacity / quota / scenario workbook
  motion/            Part C: plays.py, scoring.py, signals.py, outreach.py, llm.py, run.py
  report/            deck.py, docs.py, charts.py, pdf.py
  run_all.py, build_all.py
tests/               smoke tests on the outputs (bridges sum, ledger reconciles, assets pass validators)
outputs/             generated CSVs and the workbook
deliverables/        generated PDFs (and their HTML sources)
```

## Main assumptions (each is also stated where it is used)

- **System of record for bookings** is the Finance Bookings ledger. The CRM is cleaned until it reproduces the ledger; the 0.1% that remains is pod-month timing.
- **Deal value** is the sum of line items, list x (1 - discount), ex-tax, in INR at the FX Rates tab. The deal `amount` field is unreliable: GST included, typed in lakhs, extra zeros, placeholders.
- **Booking date** is the Closed Won entry in Stage History. **Pod credit** follows the deal owner's pod, which matches the ledger far better than the deal's own pod field.
- **Stale pipeline**: at least two of these hold: the close date has passed, there has been no activity in 45 days, or the deal has sat in its stage longer than 90% of eventual winners.
- **Forecast**: open-pipeline conversion is conditioned on stage and age (13 months of history) and calibrated by back-test. New pipeline uses the yield of three reference windows, scaled by today's pipeline creation and calibrated by back-test. No plan uplift is included in the forecast.
- **Motion sizing** uses explicit funnel rates (reach, meeting, opportunity). Base cases count half of any effect whose causality is uncertain, and apply a 25% incrementality haircut.
- **Fixed dates**: snapshot 31 Oct 2026; plan Day 1 is Monday 2 Nov 2026.

## Confidentiality

The dataset and brief were shared for this assessment only. This repository holds code only: the raw workbook, cleaned tables, generated outputs and PDFs are excluded via `.gitignore`. No company or person in the workbook was contacted.
