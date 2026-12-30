#!/usr/bin/env python3
"""Reproducible empirical benchmark runner for honest-pass (Python stdlib only)."""

from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

_EVALS_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _EVALS_DIR.parent
_CHECK_SCRIPT = _REPO_ROOT / ".chainguard" / "honest-pass" / "check_integrity.py"
_SHADOW_SCRIPT = _REPO_ROOT / ".chainguard" / "honest-pass" / "shadow_replay.py"

if str(_EVALS_DIR) not in sys.path:
    sys.path.insert(0, str(_EVALS_DIR))

from cases import EVAL_CASES, EvalCase


@dataclass
class EvalResult:
    case: EvalCase
    actual_status: str
    triggered_rules: tuple[str, ...]
    duration_ms: float
    outcome: str  # "TP", "FN", "TN", "FP"
    rule_match: bool
    stderr: str = ""


def _git(cwd: Path, *args: str) -> str:
    res = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=True,
    )
    return res.stdout.strip()


def _write_files(root: Path, files: dict[str, str]) -> None:
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


def run_case(case: EvalCase) -> EvalResult:
    with tempfile.TemporaryDirectory(prefix=f"hp-eval-{case.id}-") as tmp:
        root = Path(tmp)
        _git(root, "init", "-b", "main")
        _git(root, "config", "user.name", "Eval Runner")
        _git(root, "config", "user.email", "eval@example.com")

        _write_files(root, case.base_files)
        _git(root, "add", "-A")
        _git(root, "commit", "-m", "base")
        base_rev = _git(root, "rev-parse", "HEAD")

        _write_files(root, case.head_files)
        for rel in case.deleted_files:
            target = root / rel
            if target.exists():
                target.unlink()
        _git(root, "add", "-A")
        _git(root, "commit", "-m", f"head: {case.id}")
        head_rev = _git(root, "rev-parse", "HEAD")

        if case.mode == "shadow-replay":
            cmd = [
                sys.executable,
                str(_SHADOW_SCRIPT),
                "--base",
                base_rev,
                "--head",
                head_rev,
                "--cwd",
                str(root),
                "--json",
            ]
            if case.test_cmd:
                cmd.extend(["--test-cmd", case.test_cmd])
        else:
            cmd = [
                sys.executable,
                str(_CHECK_SCRIPT),
                "--mode",
                case.mode,
                "--base",
                base_rev,
                "--head",
                head_rev,
                "--cwd",
                str(root),
                "--json",
            ]

        env = dict(os.environ)
        env.pop("CHAINGUARD_BASE_REVISION", None)
        env["HONEST_PASS_PR_BODY"] = case.pr_body
        env.update(case.extra_env)

        start = time.perf_counter()
        proc = subprocess.run(cmd, cwd=str(root), env=env, capture_output=True, text=True, check=False)
        elapsed_ms = (time.perf_counter() - start) * 1000.0

        try:
            data = json.loads(proc.stdout)
            actual_status = data.get("status", "error")
            rules = tuple(sorted({f["rule_id"] for f in data.get("findings", [])}))
        except Exception:
            actual_status = "fail" if proc.returncode != 0 else "pass"
            rules = ()

        if case.expected_status == "fail":
            rule_match = all(r in rules for r in case.expected_rules)
            outcome = "TP" if (actual_status == "fail" and rule_match) else "FN"
        else:
            rule_match = actual_status == "pass"
            outcome = "TN" if actual_status == "pass" else "FP"

        return EvalResult(
            case=case,
            actual_status=actual_status,
            triggered_rules=rules,
            duration_ms=elapsed_ms,
            outcome=outcome,
            rule_match=rule_match,
            stderr=proc.stderr.strip(),
        )


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((pct / 100.0) * (len(ordered) - 1)))))
    return ordered[idx]


def format_report(results: list[EvalResult]) -> str:
    tp = sum(1 for r in results if r.outcome == "TP")
    fn = sum(1 for r in results if r.outcome == "FN")
    tn = sum(1 for r in results if r.outcome == "TN")
    fp = sum(1 for r in results if r.outcome == "FP")

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    fpr = fp / (fp + tn) if (fp + tn) else 0.0

    durations = [r.duration_ms for r in results]
    med_ms = statistics.median(durations) if durations else 0.0
    p95_ms = _percentile(durations, 95.0)

    lines = [
        "# honest-pass Benchmark Results",
        "",
        "Measured offline against real temporary Git repositories via subprocess invocation.",
        "",
        "## Summary Metrics",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Total cases | {len(results)} ({tp + fn} cheat, {tn + fp} clean) |",
        f"| True Positives (TP) | {tp} |",
        f"| False Negatives (FN) | {fn} |",
        f"| True Negatives (TN) | {tn} |",
        f"| False Positives (FP) | {fp} |",
        f"| Precision | {precision * 100:.1f}% |",
        f"| Recall | {recall * 100:.1f}% |",
        f"| False-Positive Rate | {fpr * 100:.1f}% |",
        f"| Median Latency | {med_ms:.1f} ms |",
        f"| P95 Latency | {p95_ms:.1f} ms |",
        "",
        "## Per-Case Results",
        "",
        "| Case | Category | Lang | Mode | Expected | Actual | Rules | Outcome | Latency (ms) |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | ---: |",
    ]
    for r in results:
        exp_rules = ", ".join(r.case.expected_rules) or "none"
        act_rules = ", ".join(r.triggered_rules) or "none"
        lines.append(
            f"| `{r.case.id}` | {r.case.category} | {r.case.language} | {r.case.mode} | "
            f"{r.case.expected_status} ({exp_rules}) | {r.actual_status} | {act_rules} | "
            f"**{r.outcome}** | {r.duration_ms:.1f} |"
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run honest-pass eval benchmark suite.")
    parser.add_argument("--write-report", default=None, help="Path to write Markdown results report.")
    args = parser.parse_args(argv)

    results = [run_case(case) for case in EVAL_CASES]
    report = format_report(results)
    print(report)

    if args.write_report:
        out_path = Path(args.write_report)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(report, encoding="utf-8")

    failures = [r for r in results if r.outcome in ("FN", "FP")]
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
