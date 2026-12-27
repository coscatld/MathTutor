"""Reproduce the offline school audit with isolated, ephemeral databases.

Usage: python scripts/check_highschool.py [--baseline] [--output build/eval/school]
The optional baseline is read from local Git objects, never downloaded.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BASELINE = "648c2ff7485daf7dead28cecf21af71e2c9d8710"
BENCH = ROOT / "benchmarks/highschool/offline.py"


def checks(source: Path, out: Path):
    out.mkdir(exist_ok=True, parents=True)
    env = dict(os.environ, PYTHONPATH=str(source/"src"), PYTHONUTF8="1")
    env.pop("MATHTUTOR_DISABLE_BANK_LOOKUP", None)

    def run(*args, stdout=None):
        subprocess.run([sys.executable, *args], cwd=source, env=env, check=True, stdout=stdout)

    run(str(BENCH), "--output", str(out/"hs"))
    with (out/"steps.json").open("w",encoding="utf-8") as file:
        run("benchmarks/steps/evaluate.py", stdout=file)
    run("scripts/learning_loop/eval.py", "--data-dir", "scripts/learning_loop/fixtures",
        "--checkpoint-dir", "scripts/learning_loop/checkpoints", "--seed", "0", "--output-dir", str(out/"probes"))
    run("scripts/tutor_multiturn_eval.py", "--output", str(out/"multiturn"))
    run("scripts/audit_question_bank.py", "--output-dir", str(out/"bank"))
    run("scripts/audit_curriculum_math.py", "--output", str(out/"math.json"))
    if source == ROOT:
        run("scripts/audit_highschool.py")
        run("-m", "pytest", "-q", "tests/test_highschool_workbench.py", "tests/test_highschool_bank.py",
            "tests/test_highschool_comparison.py", "tests/test_open_teaching.py",
            "tests/test_math_claims_inequalities.py", "tests/test_turn_traces.py")


def evidence(directory: Path, baseline: bool):
    """Collect only aggregate checks and synthetic conversations. Never load user data."""
    digest = hashlib.sha256((BENCH.parent / "seen.json").read_bytes()).hexdigest()
    report = {"base": BASELINE, "seen_sha256": digest, "evaluation": "offline-seen"}
    for label in (["b0", "candidate"] if baseline else ["candidate"]):
        root = directory / label

        def read(name):
            return json.loads((root / name).read_text(encoding="utf-8"))

        multi = read("multiturn/tutor-multiturn-template.json")
        math = read("math.json")
        scores = read("probes/metrics.json")["results"]
        report[label] = {
            "summary": read("hs/summary.json"),
            "routes": read("hs/routes.json"),
            "steps": read("steps.json"),
            "multiturn": {k: multi[k] for k in ("math", "scenarios_passed", "scenarios_total", "release_gate")},
            "curriculum": {k: math[k] for k in ("source_sha256", "checks", "passed")},
            "signed_subtraction": {
                k: {m: v["signed_subtraction"][m] for m in ("known_episodes", "correct_supported")}
                for k, v in scores.items()
            },
        }
        with (directory / f"{label}.jsonl").open("w", encoding="utf-8") as out:
            for name in ("turns", "notation"):
                for row in read(f"hs/{name}.json"):
                    print(json.dumps(row, ensure_ascii=False), file=out)
    (directory / "offline.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", action="store_true")
    parser.add_argument("--output", type=Path, default=ROOT/"build/eval/school")
    args = parser.parse_args()
    output = args.output.resolve()
    if args.baseline:
        with tempfile.TemporaryDirectory(prefix="mathtutor-b0-") as tmp:
            base = Path(tmp)/"original"
            subprocess.run(["git","clone","--quiet","--local","--no-checkout",str(ROOT),str(base)], check=True)
            subprocess.run(["git","checkout","--quiet","--detach",BASELINE],cwd=base,check=True)
            checks(base,output/"b0")
    checks(ROOT,output/"candidate")
    evidence(output, args.baseline)
