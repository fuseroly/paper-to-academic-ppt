#!/usr/bin/env python3
"""Probe runtime dependencies for the paper-to-academic-ppt skill.

Writes <work>/env_report.json and prints a summary. Informational: always exits 0.
"""
import argparse
import importlib
import json
import os
import shutil
import sys


def probe_module(name):
    try:
        m = importlib.import_module(name)
        return {"available": True, "version": getattr(m, "__version__", "unknown")}
    except Exception as e:
        return {"available": False, "error": str(e)[:120]}


def probe_bin(names):
    for n in names:
        p = shutil.which(n)
        if p:
            return {"available": True, "path": p}
    for p in (
        "/usr/bin/soffice", "/usr/local/bin/soffice", "/opt/libreoffice/program/soffice",
        "/Applications/LibreOffice.app/Contents/MacOS/soffice",
        r"C:\Program Files\LibreOffice\program\soffice.exe",
    ):
        if os.path.exists(p):
            return {"available": True, "path": p}
    return {"available": False}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    os.makedirs(args.work, exist_ok=True)

    report = {
        "python": sys.version.split()[0],
        "modules": {
            "pptx": probe_module("pptx"),
            "fitz": probe_module("fitz"),
            "PIL": probe_module("PIL"),
            "matplotlib": probe_module("matplotlib"),
            "lxml": probe_module("lxml"),
        },
        "binaries": {
            "pdftotext": probe_bin(["pdftotext"]),
            "pdftoppm": probe_bin(["pdftoppm"]),
            "soffice": probe_bin(["soffice", "libreoffice"]),
            "tesseract": probe_bin(["tesseract"]),
        },
    }
    missing = [k for k, v in report["modules"].items() if not v["available"] and k in ("pptx", "fitz", "PIL")]
    report["pip_install_suggestion"] = (
        "python3 -m pip install --quiet " + " ".join(
            {"pptx": "python-pptx", "fitz": "pymupdf", "PIL": "pillow"}[m] for m in missing
        )
    ) if missing else None
    report["fallbacks"] = {
        "no_pptx": "scripts/fallback_pptx.py writes editable OOXML with zero dependencies (default theme only)",
        "no_fitz": "pdftotext for text; pdftoppm page renders; figure crops unavailable -> cite page renders honestly",
        "no_soffice": "render_preview.py emits clearly-labeled schematic previews instead of a renderer export",
    }
    out = os.path.join(args.work, "env_report.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print("env_report ->", out)


if __name__ == "__main__":
    main()