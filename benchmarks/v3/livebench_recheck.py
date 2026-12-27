"""Post-hoc V3-only diagnostic on the same spatial sample.

This does not update the original comparison. Run after scoring that experiment
and fixing the product. Never pool these rows into the original test set.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

from benchmarks.highschool import compare
from benchmarks.v3 import livebench_spatial as initial

LOG = initial.INSTALL / "spatial_recheck_outputs.jsonl"
MANIFEST = initial.INSTALL / "spatial_recheck_manifest.json"
REPORT = initial.REPORT.with_name("livebench_spatial_recheck.json")


def check_protocol(before, after):
    """The sole permitted change is the shipped MathTutor product."""
    if before["product_sha256"] == after["product_sha256"]:
        raise ValueError("Expected an updated product build")
    if after != {**before, "product_sha256": after["product_sha256"]}:
        raise ValueError("The original sample, budget, evaluator or model changed")


def prepare_recheck():
    initial.verify_files()
    items = json.loads(initial.INPUTS.read_text(encoding="utf-8"))
    if items != initial.sample():
        raise ValueError("The precommitted questions changed")
    previous = json.loads(initial.MANIFEST.read_text())
    current = initial.manifest(items)
    check_protocol(previous, current)
    metadata = dict(kind="post_hoc_diagnostic", original_product=previous["product_sha256"],
                    script_sha256=compare.digest(Path(__file__).read_bytes()), **current)
    return items, metadata


def run():
    import mathtutor
    if Path(mathtutor.__file__).resolve().parents[2] != initial.INSTALL.parents[2]:
        raise RuntimeError("Use V3 sources via PYTHONPATH=src")
    if not initial.REPORT.is_file():
        raise RuntimeError("Score the initial comparison before starting the diagnostic")
    os.environ["MATHTUTOR_DISABLE_BANK_LOOKUP"] = "1"
    tempfile.tempdir = str(initial.INSTALL)
    items, metadata = prepare_recheck()
    with MANIFEST.open("x", encoding="utf-8") as stream:
        json.dump(metadata, stream)
    with initial.relay() as (server, url), LOG.open("x", encoding="utf-8") as stream:
        for index, item in enumerate(items, 1):
            row = initial.run_turn(server, url, None, "v3", item)
            print(json.dumps(row), file=stream, flush=True)
            print(index, row["trace"]["finish"], row["status"], flush=True)


def validate_rows(items, rows):
    expected = {(q["id_sha256"], initial.sha(q["text"]), "v3") for q in items}
    actual = {(r["id_sha256"], r["input_sha256"], r["system"]) for r in rows}
    if len(rows) != len(items) or len(expected) != initial.COUNT or expected != actual:
        raise ValueError("Incomplete or mismatched V3 diagnostic")
    if any(r["trace"]["calls"] not in (0, 1) for r in rows):
        raise ValueError("Unexpected model calls")


def score():
    import duckdb

    items, metadata = prepare_recheck()
    if metadata != json.loads(MANIFEST.read_text()):
        raise RuntimeError("Protocol changed during the diagnostic")
    rows = [json.loads(line) for line in LOG.read_text(encoding="utf-8").splitlines()]
    validate_rows(items, rows)
    previous = json.loads(initial.REPORT.read_text(encoding="utf-8"))
    if previous["manifest"] != json.loads(initial.MANIFEST.read_text()):
        raise RuntimeError("Original report differs from the frozen manifest")
    validate_rows(items, [row for row in previous["paired"] if row["system"] == "v3"])
    sys.path.insert(0, str(initial.INSTALL))
    from livebench.judges.v1 import common
    from livebench.judges.v1.reasoning.spatial import utils
    for module in (common, utils):
        if not Path(module.__file__).resolve().is_relative_to(initial.INSTALL):
            raise RuntimeError("Unexpected LiveBench installation")
    gold = {initial.sha(qid): key for qid, key in duckdb.execute(
        "SELECT question_id,ground_truth FROM read_parquet(?) WHERE task='spatial'",
        [str(initial.INSTALL / "livebench.parquet")]).fetchall()}
    for row in rows:
        answer = row.pop("output")
        row["response_sha256"] = initial.sha(answer)
        question = dict(task="spatial", ground_truth=gold[row["id_sha256"]], turns=[""])
        value, row["status"] = common.score_answer("spatial", question, answer, row["status"])
        row["correct"] = int(value)
    report = dict(manifest=metadata, initial_report_sha256=compare.digest(initial.REPORT.read_bytes()),
                  systems={"v3": initial.aggregate(rows)["v3"]}, paired=rows)
    REPORT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(report["systems"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "score"))
    {"run": run, "score": score}[parser.parse_args().action]()
