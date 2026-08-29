"""
Sprint A0 — Full Pipeline Runner
=================================
Runs the complete A0 end-to-end proof in sequence:

  STEP → Import → Geometry Inspection → Validation →
  Technical Drawing → PDF → DXF → DWG Investigation →
  Summary Report
"""

import os
import sys
import json
import subprocess
import logging
from datetime import datetime

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
log = logging.getLogger(__name__)

BASE_DIR     = os.path.dirname(__file__)
SCRIPTS_DIR  = BASE_DIR
REPORTS_DIR  = os.path.join(BASE_DIR, "..", "reports")
os.makedirs(REPORTS_DIR, exist_ok=True)


PIPELINE = [
    ("s01_environment_discovery",  "Environment Discovery"),
    ("s02_create_step_model",      "STEP Model Creation"),
    ("s03_step_import_and_inspect","STEP Import & Geometry Inspection"),
    ("s04_validation",             "Geometry Validation"),
    ("s05_techdraw_views",         "TechDraw-equivalent Drawing Views"),
    ("s06_export_pdf_dxf_dwg",     "PDF / DXF / DWG Export"),
]


def run_step(script_name: str, label: str) -> dict:
    script_path = os.path.join(SCRIPTS_DIR, script_name + ".py")
    print(f"\n{'='*60}")
    print(f"PIPELINE: {label}")
    print(f"Script:   {script_path}")
    print(f"{'='*60}")

    start = datetime.utcnow()
    result = subprocess.run(
        [sys.executable, script_path],
        capture_output=False,
        text=True,
    )
    elapsed = (datetime.utcnow() - start).total_seconds()

    status = "PASS" if result.returncode == 0 else "FAIL"
    print(f"\n→ {label}: {status}  (exit={result.returncode}, {elapsed:.1f}s)")

    return {
        "script": script_name,
        "label": label,
        "status": status,
        "exit_code": result.returncode,
        "elapsed_seconds": elapsed,
    }


def main():
    print("=" * 60)
    print("SPRINT A0 — FULL PIPELINE")
    print("=" * 60)
    print(f"Start: {datetime.utcnow().isoformat()}Z")

    pipeline_results = []
    for script_name, label in PIPELINE:
        result = run_step(script_name, label)
        pipeline_results.append(result)
        if result["status"] == "FAIL":
            print(f"\nWARNING: {label} failed. Continuing with remaining steps...")

    # Summary
    print(f"\n{'='*60}")
    print("PIPELINE SUMMARY")
    print(f"{'='*60}")
    passed = sum(1 for r in pipeline_results if r["status"] == "PASS")
    failed = sum(1 for r in pipeline_results if r["status"] == "FAIL")

    for r in pipeline_results:
        icon = "✓" if r["status"] == "PASS" else "✗"
        print(f"  {icon} {r['label']:45s} {r['status']}")

    print(f"\n  TOTAL: {passed} PASS, {failed} FAIL")

    # Save pipeline report
    report = {
        "sprint": "A0",
        "title": "Full Pipeline Run",
        "steps": pipeline_results,
        "summary": {"pass": passed, "fail": failed, "total": len(pipeline_results)},
        "timestamp": datetime.utcnow().isoformat() + "Z",
    }
    report_path = os.path.join(REPORTS_DIR, "pipeline_report.json")
    with open(report_path, "w") as f:
        json.dump(report, f, indent=2)
    print(f"\nPipeline report → {report_path}")

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
