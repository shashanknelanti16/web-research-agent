"""Run a dataset through the live researcher, grade every run from its trace, write a scorecard.

    python -m demo.researcher.evalsuite --dataset datasets/phase2.jsonl --batch v1

Needs GEMINI_API_KEY and TAVILY_API_KEY (.env is loaded). Runs go in parallel through one
shared model client, so they share one rate limiter; each run writes its own trace file.
"""

import argparse
import csv
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from agentflight.evals.grounding import GroundingVerdict, check
from agentflight.llm import GeminiClient, RetryingModelClient
from agentflight.tools import TavilySearchTransport
from agentflight.trace import TraceRecorder
from agentflight.trace.viewer import render_markdown
from demo.researcher.__main__ import load_dotenv
from demo.researcher.agent import build_researcher, initial_state


def run_case(case: dict, machine, out_dir: Path) -> dict:
    trace_path = out_dir / f"{case['id']}.trace.jsonl"
    state = initial_state(case["query"])
    error = None
    started = time.perf_counter()
    try:
        with TraceRecorder(trace_path) as recorder:
            state = machine.run(state, recorder=recorder)
    except Exception as exc:  # the trace already holds the failure
        error = f"{type(exc).__name__}: {exc}"
    wall_s = round(time.perf_counter() - started, 1)
    final = state.model_dump()
    verdict = (
        check(case["kind"], final)
        if error is None
        else GroundingVerdict(False, f"run failed: {error}")
    )
    md_path = trace_path.with_suffix("").with_suffix(".md")
    md_path.write_text(render_markdown(trace_path), encoding="utf-8")
    calls = final.get("model_calls", [])
    return {
        "id": case["id"],
        "kind": case["kind"],
        "tags": ",".join(case.get("tags", [])),
        "passed": verdict.passed,
        "reason": verdict.reason,
        "citations": len(verdict.citations),
        "unsourced_citations": len(verdict.unsourced_citations),
        "uncited_sentences": len(verdict.uncited_sentences),
        "tool_calls": verdict.tool_calls,
        "model_calls": len(calls),
        "steps": final.get("step_count"),
        "input_tokens": final.get("input_tokens"),
        "output_tokens": final.get("output_tokens"),
        "thinking_tokens": final.get("thinking_tokens"),
        "api_s": round(sum(c.get("api_ms", 0) for c in calls) / 1000, 1),
        "waited_s": round(sum(c.get("waited_ms", 0) for c in calls) / 1000, 1),
        "retries": sum(len(c.get("retries", [])) for c in calls),
        "wall_s": wall_s,
        "error": error,
        "trace": str(trace_path),
        "log": str(md_path),
        "details": verdict.to_dict(),
    }


def regrade(dataset: str, batch: str) -> int:
    """Re-run the grader on a batch's saved traces, e.g. after fixing the grader."""
    out_dir = Path("runs") / batch
    rows = json.loads((out_dir / "results.json").read_text(encoding="utf-8"))
    lines = Path(dataset).read_text(encoding="utf-8").splitlines()
    cases = [json.loads(line) for line in lines if line.strip()]
    kinds = {case["id"]: case["kind"] for case in cases}
    for row in rows:
        state = None
        for line in Path(row["trace"]).read_text(encoding="utf-8").splitlines():
            event = json.loads(line)
            if event.get("kind") == "step_completed":
                state = event["state"]
        verdict = (
            check(kinds[row["id"]], state)
            if state and not row["error"]
            else GroundingVerdict(False, row["reason"])
        )
        row.update(
            passed=verdict.passed,
            reason=verdict.reason,
            citations=len(verdict.citations),
            unsourced_citations=len(verdict.unsourced_citations),
            uncited_sentences=len(verdict.uncited_sentences),
            details=verdict.to_dict(),
        )
        print(f"{row['id']:<22} {'PASS' if row['passed'] else 'FAIL'}  {row['reason'][:90]}")
    (out_dir / "results.json").write_text(
        json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"\n{sum(r['passed'] for r in rows)}/{len(rows)} passed after re-grading")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m demo.researcher.evalsuite")
    parser.add_argument("--dataset", default="datasets/phase2.jsonl")
    parser.add_argument("--batch", required=True)
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--rpm", type=float, default=10.0)
    parser.add_argument("--only", help="comma-separated case ids")
    parser.add_argument(
        "--regrade", action="store_true", help="grade the saved traces again; no model calls"
    )
    parser.add_argument(
        "--snippet-chars",
        type=int,
        default=500,
        help="trim each search result to this many characters; 0 = no trimming",
    )
    args = parser.parse_args()
    if args.regrade:
        return regrade(args.dataset, args.batch)

    load_dotenv()
    for key in ("GEMINI_API_KEY", "TAVILY_API_KEY"):
        if not os.environ.get(key):
            print(f"missing {key} (put it in .env)")
            return 2
    cases = [
        json.loads(line)
        for line in Path(args.dataset).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if args.only:
        cases = [c for c in cases if c["id"] in set(args.only.split(","))]

    model = RetryingModelClient(GeminiClient(max_tokens=2048), requests_per_minute=args.rpm)
    machine = build_researcher(
        model,
        TavilySearchTransport(os.environ["TAVILY_API_KEY"]),
        snippet_chars=args.snippet_chars or None,
    )
    out_dir = Path("runs") / args.batch
    out_dir.mkdir(parents=True, exist_ok=True)

    lock, done = threading.Lock(), [0]

    def one(case: dict) -> dict:
        row = run_case(case, machine, out_dir)
        with lock:
            done[0] += 1
            print(
                f"[{done[0]}/{len(cases)}] {row['id']:<22} {'PASS' if row['passed'] else 'FAIL'} {row['wall_s']:>6}s  {row['reason'][:90]}"
            )
        return row

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        rows = list(pool.map(one, cases))

    (out_dir / "results.json").write_text(
        json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    with (out_dir / "results.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f, fieldnames=[k for k in rows[0] if k != "details"], extrasaction="ignore"
        )
        writer.writeheader()
        writer.writerows(rows)
    passed = sum(r["passed"] for r in rows)
    print(
        f"\n{passed}/{len(rows)} passed · results in {out_dir}/results.csv · readable logs: {out_dir}/*.md"
    )
    for kind in sorted({r["kind"] for r in rows}):
        group = [r for r in rows if r["kind"] == kind]
        print(f"  {kind:<10} {sum(r['passed'] for r in group)}/{len(group)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
