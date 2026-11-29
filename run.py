"""One command for the whole submission.

    python run.py --input data/raw/Mitigata_Founders_Office_Assignment_Dataset.xlsx [--out-dir .] [--llm] [--no-reports]

Creates, under --out-dir:
  data/clean/       cleaned tables and data-quality log
  outputs/          Part A/B/C analysis outputs and Capacity_and_Target_Model.xlsx
  deliverables/     the three PDFs (needs Microsoft Edge or Google Chrome installed; skipped with --no-reports)
"""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from mitigata import capacity_model, run_all  # noqa: E402
from mitigata.build_all import recalc_excel  # noqa: E402
from mitigata.clean import SchemaError  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", required=True, help="raw CRM + finance export (.xlsx)")
    ap.add_argument("--out-dir", default=".", help="folder that will hold data/clean, outputs and deliverables")
    ap.add_argument("--llm", action="store_true", help="optional tone rewrite of outreach copy with the Claude API")
    ap.add_argument("--no-reports", action="store_true", help="skip the PDF deck and documents")
    a = ap.parse_args()
    t = time.time()
    try:
        h = run_all.run(a.input, a.out_dir, a.llm)
    except (FileNotFoundError, SchemaError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    x = capacity_model.build(a.out_dir)
    print(f"capacity model: {x} (formula values cached by Excel: {recalc_excel(x)})")
    if not a.no_reports:
        from mitigata.report import deck, docs
        print("deck:", deck.build(a.out_dir))
        print("docs:", ", ".join(str(p) for p in docs.build(a.out_dir)))
    print(f"forecast base {h['forecast_cr']['base']} Cr | commit {h['commit_cr']} | plan {h['plan_adjusted_cr']:.1f} | {time.time() - t:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
