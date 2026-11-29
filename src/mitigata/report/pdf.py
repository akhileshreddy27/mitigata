"""Print an HTML file to PDF with a local Chromium browser (Edge or Chrome), headless."""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    "/usr/bin/google-chrome", "/usr/bin/chromium", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
]


def find_browser() -> str | None:
    for c in CANDIDATES:
        if os.path.exists(c):
            return c
    return shutil.which("msedge") or shutil.which("chrome") or shutil.which("chromium")


def html_to_pdf(html: Path, pdf: Path) -> bool:
    b = find_browser()
    if not b:
        print("No Chromium browser found; HTML written, PDF skipped:", html)
        return False
    cmd = [b, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", "--run-all-compositor-stages-before-draw",
           f"--print-to-pdf={pdf.resolve()}", html.resolve().as_uri()]
    subprocess.run(cmd, check=True, capture_output=True, timeout=180)
    return pdf.exists()
