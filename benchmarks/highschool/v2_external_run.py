"""Run one entire frozen phase over B0/B1/M, or audit a published report without a model."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys

import httpx

if __package__:
    from . import v2_external_score as score
else:
    import v2_external_score as score

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def verify_log(log, expected):
    if (not log.exists() or not log.with_suffix(".json").exists() or
            Counter(json.loads(line)["id"] for line in log.read_text(encoding="utf-8").splitlines()) != expected):
        raise ValueError(f"Incomplete {log.stem}. Finish development before holdout.")


def run(work, phase, output):
    inputs = work/"private"/"inputs.json"
    records = work/"records"
    expected = {s: Counter(q["id"] for q in score.read(inputs) if q["split"] == s) for s in score.SPLITS}
    if not all(expected.values()):
        raise ValueError("Expected distinct development and holdout partitions")
    if httpx.get("http://127.0.0.1:18767/v1/chat/completions", timeout=60, trust_env=False).status_code != 405:
        raise RuntimeError("Start the dedicated local classifier first")
    for split in score.SPLITS:
        for system in score.SYSTEMS:
            log = records/f"{system}-{split}.jsonl"
            if phase == "holdout" and split == "dev":
                verify_log(log, expected[split])
            # Also check fingerprints of completed development runs before starting any held-out calls.
            product = work/("b0" if system == "B0" else "m")/"src"
            env = {**os.environ, "PYTHONPATH": str(product.resolve())}
            subprocess.run([sys.executable, str(HERE/"v2_external.py"), str(inputs),
                            system, split, str(records)], check=True, env=env)
            verify_log(log, expected[split])
        if phase == "dev":
            return
    subprocess.run([sys.executable, str(HERE/"v2_external_score.py"), str(inputs.parent),
                    str(records), str(output)], check=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=["dev", "holdout", "all", "audit"])
    p.add_argument("--work", type=Path, default=ROOT/"build"/"v2"/"external")
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    if args.phase == "audit":
        count = score.audit_public(args.output or ROOT/"docs"/"eval"/"v2"/"external")
        print(count, "text-free outcomes checked, excluding metrics requiring private labels")
    else:
        run(args.work, args.phase, args.output or args.work/"report")
