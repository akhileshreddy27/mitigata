"""Rebuild everything from a raw export:

    python -m mitigata.build_all --raw data/raw/<export>.xlsx [--llm]

1. run_all          cleaned data + Part A/B/C outputs
2. capacity_model   outputs/Capacity_and_Target_Model.xlsx (recalculated in Excel when available)
3. report.deck      deliverables/Part_A_Board_Deck.pdf
4. report.docs      deliverables/Part_B_GTM_Plan.pdf, deliverables/Part_C_Executed_Motion.pdf
"""
from __future__ import annotations

import argparse
import platform
import subprocess
import time
from pathlib import Path

from . import capacity_model, run_all
from .report import deck, docs


def recalc_excel(path: Path) -> bool:
    """Cache formula results so non-Excel readers see values (Windows + Excel only)."""
    if platform.system() != "Windows":
        return False
    ps = (f"$xl=New-Object -ComObject Excel.Application;$xl.Visible=$false;$xl.DisplayAlerts=$false;"
          f"$wb=$xl.Workbooks.Open('{path.resolve()}');$xl.CalculateFull();$wb.Save();$wb.Close($true);$xl.Quit()")
    try:
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True, capture_output=True, timeout=180)
        return True
    except Exception:
        return False


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--raw", required=True)
    ap.add_argument("--root", default=".")
    ap.add_argument("--llm", action="store_true")
    a = ap.parse_args()
    t = time.time()
    h = run_all.run(a.raw, a.root, a.llm)
    x = capacity_model.build(a.root)
    print("capacity model:", x, "| recalculated in Excel:", recalc_excel(x))
    print("deck:", deck.build(a.root))
    print("docs:", docs.build(a.root))
    print(f"forecast {h['forecast_cr']} | motions {h['motions_cr']} | total {time.time() - t:.0f}s")


if __name__ == "__main__":
    main()
