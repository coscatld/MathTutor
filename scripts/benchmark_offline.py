"""Run the repository's three reproducible, model-free checks from one command."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build" / "offline-bench"


def run(*args: str | Path) -> str:
    print(f"[offline] {args[0]}", flush=True)
    result = subprocess.run(
        [sys.executable, *args],
        cwd=ROOT,
        check=False,
        stdout=subprocess.PIPE,
        encoding="utf-8",
        env=dict(os.environ, PYTHONPATH=str(ROOT / "src"), PYTHONUTF8="1"),
    )
    if result.returncode:
        print(result.stdout, file=sys.stderr)
        result.check_returncode()
    return result.stdout


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    summary = OUT / "summary.json"
    # Never leave an old green summary behind if a child process fails.
    summary.unlink(missing_ok=True)

    steps = json.loads(run("benchmarks/steps/evaluate.py"))
    (OUT / "steps.json").write_text(json.dumps(steps, indent=2) + "\n", encoding="utf-8")
    steps.pop("results")
    steps["passed"] = (
        steps["cases"] > 0 and steps["matched"] == steps["cases"] and steps["false_completions"] == 0
    )

    loop = Path("scripts/learning_loop")
    run(
        loop / "eval.py",
        "--seed",
        "0",
        "--data-dir",
        loop / "fixtures",
        "--checkpoint-dir",
        loop / "checkpoints",
        "--output-dir",
        OUT / "learning_loop",
    )
    metrics = json.loads((OUT / "learning_loop/metrics.json").read_text(encoding="utf-8"))
    learning = {
        "seed": metrics["seed"],
        "passed": metrics["primary_gate"]["passed"],
        "signed_subtraction": {
            name: {k: domains["signed_subtraction"][k] for k in ("correct_supported", "known_episodes")}
            for name, domains in metrics["results"].items()
        },
    }

    run("scripts/tutor_multiturn_eval.py", "--mode", "template", "--output", OUT)
    report = json.loads((OUT / "tutor-multiturn-template.json").read_text(encoding="utf-8"))
    multiturn = {k: report[k] for k in ("suite", "mode", "scenarios_passed", "scenarios_total", "math")}
    multiturn["passed"] = report["release_gate"]["passed"]

    checks = {"steps": steps, "learning_loop": learning, "multiturn": multiturn}
    passed = all(item["passed"] for item in checks.values())
    result = json.dumps({"passed": passed, **checks}, indent=2)
    summary.write_text(result + "\n", encoding="utf-8")
    print(result)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
