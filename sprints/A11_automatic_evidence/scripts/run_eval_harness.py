"""
run_eval_harness.py — Sprint A11: multi-sample evaluation of the drawing pipeline
================================================================================

Runs the end-to-end pipeline (run_mvp_demo.run_pipeline) N times per part and
aggregates what one live run cannot show: how often a proposal passes the
validator first time, how many repair rounds it needs, how often the sheet ends
COMPLETE_VERIFIED, and the latency spread.

    python run_eval_harness.py                          # mock provider, 3 samples, all parts
    python run_eval_harness.py --parts hole_plate --samples 5
    python run_eval_harness.py --auto-evidence          # evidence extracted from each STEP
    python run_eval_harness.py --provider real --confirm-live --samples 5

The mock provider is deterministic, so its samples are identical: it checks the
harness and the pipeline, not model variance. `--provider real` sends the prompt
(STEP-derived evidence and the engineering request) to the configured LLM API and
uses its quota, so it also needs --confirm-live.

Outputs <outdir>/eval_results.json and <outdir>/eval_summary.md; each sample's
full pipeline output is kept under <outdir>/<part>/sample_NN/.
"""

import argparse
import contextlib
import io
import json
import os
import statistics
import sys
import time
from datetime import datetime

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, ROOT)

SPRINTS = os.path.join(ROOT, "sprints")
PARTS = {
    "reference_plate": {
        "step": os.path.join(SPRINTS, "A4_reference_drawing_workflow", "outputs", "reference_part.step"),
        "request": os.path.join(SPRINTS, "A8_constrained_llm_drawingspec", "examples", "engineering_request.json"),
        "evidence": os.path.join(SPRINTS, "A4_reference_drawing_workflow", "examples", "reference_part_spec.json"),
    },
    "stepped_block": {
        "step": os.path.join(SPRINTS, "A9_generalization", "fixtures", "stepped_block.step"),
        "request": os.path.join(SPRINTS, "A9_generalization", "fixtures", "engineering_request_stepped_block.json"),
        "evidence": os.path.join(SPRINTS, "A9_generalization", "fixtures", "stepped_block_spec.json"),
    },
    "feature_plate": {
        "step": os.path.join(SPRINTS, "A10_drawing_completion", "fixtures", "feature_plate.step"),
        "request": os.path.join(SPRINTS, "A10_drawing_completion", "fixtures", "engineering_request_feature_plate.json"),
        "evidence": os.path.join(SPRINTS, "A10_drawing_completion", "fixtures", "feature_plate_spec.json"),
    },
    "hole_plate": {
        "step": os.path.join(SPRINTS, "A11_automatic_evidence", "fixtures", "hole_plate.step"),
        "request": os.path.join(SPRINTS, "A11_automatic_evidence", "fixtures", "engineering_request_hole_plate.json"),
        "evidence": os.path.join(SPRINTS, "A11_automatic_evidence", "fixtures", "hole_plate_spec.json"),
    },
}


def sample_record(rc, data, wall_seconds):
    """Flatten one pipeline result into the metrics the harness aggregates."""
    data = data or {}
    attempts = data.get("validation_attempts") or []
    summary = data.get("drawing_summary") or {}
    trace = data.get("llm_execution_trace") or {}
    return {
        "exit_code": rc,
        "execution_status": data.get("execution_status") or data.get("status"),
        "message": data.get("message"),
        "completeness": data.get("drawing_completeness"),
        "validator_rounds": len(attempts),
        "first_round_pass": bool(attempts) and attempts[0].get("status") == "PASS",
        "final_validator_status": attempts[-1].get("status") if attempts else None,
        "rejection_reasons": [a.get("reason") for a in attempts if a.get("status") != "PASS"],
        "model": trace.get("succeeded_model") or (data.get("llm_provider") or {}).get("model_name"),
        "llm_latency_seconds": trace.get("total_latency_seconds"),
        "wall_seconds": round(wall_seconds, 2),
        "annotations_total": summary.get("annotations_total"),
        "annotations_verified": summary.get("annotations_verified"),
        "sheet": summary.get("sheet_size"),
        "scale": summary.get("scale"),
    }


def _pct(n, d):
    return round(100.0 * n / d, 1) if d else None


def _p95(values):
    if not values:
        return None
    v = sorted(values)
    return round(v[min(len(v) - 1, int(round(0.95 * (len(v) - 1))))], 1)


def aggregate(samples):
    n = len(samples)
    rounds = [s["validator_rounds"] for s in samples if s["validator_rounds"]]
    lat = [s["llm_latency_seconds"] for s in samples if isinstance(s.get("llm_latency_seconds"), (int, float))]
    wall = [s["wall_seconds"] for s in samples]
    cover = [s["annotations_verified"] / s["annotations_total"] for s in samples
             if s.get("annotations_total") and s.get("annotations_verified") is not None]
    return {
        "samples": n,
        "pipeline_success_pct": _pct(sum(1 for s in samples if s["exit_code"] == 0), n),
        "complete_verified_pct": _pct(sum(1 for s in samples if s["completeness"] == "COMPLETE_VERIFIED"), n),
        "first_round_pass_pct": _pct(sum(1 for s in samples if s["first_round_pass"]), n),
        "mean_validator_rounds": round(statistics.mean(rounds), 2) if rounds else None,
        "max_validator_rounds": max(rounds) if rounds else None,
        "mean_verified_ratio": round(statistics.mean(cover), 3) if cover else None,
        "llm_latency_mean_s": round(statistics.mean(lat), 1) if lat else None,
        "llm_latency_p95_s": _p95(lat),
        "wall_mean_s": round(statistics.mean(wall), 1) if wall else None,
        "models": sorted({s["model"] for s in samples if s.get("model")}),
        "rejection_reasons": sorted({r for s in samples for r in s["rejection_reasons"] if r}),
    }


def write_summary(results, path):
    lines = [
        "# Drawing pipeline evaluation",
        "",
        f"Date: {results['timestamp'][:10]}. Provider `{results['provider']}`, {results['samples_per_part']} "
        f"sample(s) per part, evidence: {'extracted from STEP' if results['auto_evidence'] else 'supplied files'}.",
        "",
        "| Part | Samples | Pipeline OK | COMPLETE_VERIFIED | First-round PASS | Mean rounds | Verified ratio | LLM latency mean / p95 (s) | Models |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for part, agg in results["parts"].items():
        a = agg["aggregate"]
        lat = "-" if a["llm_latency_mean_s"] is None else f"{a['llm_latency_mean_s']} / {a['llm_latency_p95_s']}"
        lines.append(f"| {part} | {a['samples']} | {a['pipeline_success_pct']}% | {a['complete_verified_pct']}% | "
                     f"{a['first_round_pass_pct']}% | {a['mean_validator_rounds']} | {a['mean_verified_ratio']} | "
                     f"{lat} | {', '.join(a['models']) or '-'} |")
    reasons = {p: agg["aggregate"]["rejection_reasons"] for p, agg in results["parts"].items()
               if agg["aggregate"]["rejection_reasons"]}
    if reasons:
        lines += ["", "## Validator rejections seen", ""]
        for part, rs in reasons.items():
            lines += [f"- **{part}**: " + "; ".join(f"`{r}`" for r in rs)]
    if results["provider"] == "mock":
        lines += ["", "The mock provider is deterministic: these numbers check the pipeline, not model variance."]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--provider", choices=["mock", "real"], default="mock")
    ap.add_argument("--confirm-live", action="store_true",
                    help="Required with --provider real: the prompts go to the LLM API and use its quota")
    ap.add_argument("--samples", type=int, default=3)
    ap.add_argument("--parts", nargs="+", choices=sorted(PARTS), default=sorted(PARTS))
    ap.add_argument("--auto-evidence", action="store_true", help="Extract the evidence from each STEP file")
    ap.add_argument("--max-repair-attempts", type=int, default=None)
    ap.add_argument("--outdir", default=None)
    ap.add_argument("--verbose", action="store_true", help="Show the pipeline's own output")
    args = ap.parse_args(argv)

    if args.provider == "real" and not args.confirm_live:
        print("Refusing: --provider real sends prompts to the LLM API and uses its quota. Add --confirm-live.")
        return 2
    if args.samples < 1:
        print("--samples must be at least 1")
        return 2

    import run_mvp_demo  # noqa: E402 (needs ROOT on sys.path)

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    outdir = os.path.abspath(args.outdir or os.path.join(ROOT, "eval_outputs", f"{args.provider}_{stamp}"))
    os.makedirs(outdir, exist_ok=True)
    results = {"timestamp": datetime.now().isoformat(), "provider": args.provider,
               "samples_per_part": args.samples, "auto_evidence": args.auto_evidence, "parts": {}}

    for part in args.parts:
        cfg = PARTS[part]
        samples = []
        for i in range(1, args.samples + 1):
            sample_dir = os.path.join(outdir, part, f"sample_{i:02d}")
            t0 = time.time()
            sink = contextlib.nullcontext() if args.verbose else contextlib.redirect_stdout(io.StringIO())
            try:
                with sink:
                    rc, data = run_mvp_demo.run_pipeline(
                        step_path=cfg["step"], provider_type=args.provider, output_dir=sample_dir,
                        request_path=cfg["request"],
                        evidence_path=None if args.auto_evidence else cfg["evidence"],
                        max_repair_attempts=args.max_repair_attempts, auto_evidence=args.auto_evidence)
            except Exception as e:  # one broken sample must not end the evaluation
                rc, data = 1, {"status": "ERROR", "message": f"{type(e).__name__}: {e}"}
            rec = sample_record(rc, data, time.time() - t0)
            samples.append(rec)
            print(f"{part:16s} sample {i:2d}: exit {rec['exit_code']}  {rec['completeness'] or rec['message']}  "
                  f"rounds={rec['validator_rounds']}  verified={rec['annotations_verified']}/{rec['annotations_total']}  "
                  f"{rec['wall_seconds']}s")
        results["parts"][part] = {"samples": samples, "aggregate": aggregate(samples)}

    with open(os.path.join(outdir, "eval_results.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    write_summary(results, os.path.join(outdir, "eval_summary.md"))
    print(f"\nResults: {os.path.join(outdir, 'eval_results.json')}")
    print(f"Summary: {os.path.join(outdir, 'eval_summary.md')}")
    ok = all(p["aggregate"]["pipeline_success_pct"] == 100.0 for p in results["parts"].values())
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
