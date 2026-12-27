"""Post-hoc development control, same strong prompt augmented with M's deterministic helper.

The run stage reads prompts only. The score stage runs separately and never exports task text.
"""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import time

if __package__:
    from . import compare, v2_external as probe, v2_external_score as score
else:
    import compare
    import v2_external as probe
    import v2_external_score as score


def subset(work):
    return [r for r in score.read(work/"private"/"inputs.json")
            if r["split"] == "dev" and r["task"] in {"derivative", "solid"}]


def augment(item, tool):
    text = item["text"]
    note = tool(text, text, "solution")
    if not note:
        return item, False
    return dict(item, text="本地数学工具的输出可能不完整或不相关，请自行核对。\n"+note+"\n题目\n"+text), True


def run(work):
    import mathtutor
    from mathtutor.application.highschool import teach

    product = Path(mathtutor.__file__).resolve().parents[2]
    os.environ["MATHTUTOR_DISABLE_BANK_LOOKUP"] = "1"
    spec = score.read(work/"records"/"M-dev.json")
    if spec["product"] != compare.source_hash(product):
        raise ValueError("Use the frozen M checkout")
    directory = work/"tools"
    directory.mkdir(exist_ok=True)
    items = subset(work)
    info = dict(product=spec["product"], baseline_prompt=compare.digest(compare.PROMPT),
                data=compare.digest(items), driver=compare.digest(Path(__file__).read_bytes()),
                protocol=spec["protocol"], revision=probe.REVISION)
    for file, expected in info["protocol"].items():
        if compare.digest((probe.HERE/file).read_bytes()) != expected:
            raise ValueError("Changed model protocol")
    if (directory/"manifest.json").exists() and score.read(directory/"manifest.json") != info:
        raise ValueError("Incompatible run")
    score.write(directory/"manifest.json", info)
    log = directory/"records.jsonl"
    seen = {json.loads(s)["id"] for s in log.read_text(encoding="utf-8").splitlines()} if log.exists() else set()
    for item in items:
        if item["id"] in seen:
            continue
        start = time.perf_counter()
        supplied, got_tool = augment(item, teach)
        row = probe.classify(supplied, "B1")
        row.update(system="B1+tools", augmented_input_hash=row["input_hash"],
                   input_hash=compare.digest(item["text"]), used_tool=got_tool,
                   full_seconds=time.perf_counter()-start)
        with log.open("a", encoding="utf8") as sink:
            print(json.dumps(row), file=sink)
        print(row["id"], row["status"], row["used_tool"], flush=True)


def report(work, output):
    gold = score.read(work/"private"/"gold.json")
    items = {i["id"]: i for i in subset(work)}
    records, detail = [], []
    for name, path in [("B1", work/"records"/"B1-dev.jsonl"), ("B1+tools", work/"tools"/"records.jsonl")]:
        raw = [json.loads(s) for s in path.read_text(encoding="utf-8").splitlines()]
        rows = [score.score_row(items[r["id"]], r, gold[r["id"]], name) for r in raw if r["id"] in items]
        if Counter(r["id"] for r in rows) != Counter(items.keys()):
            raise ValueError("Missing or duplicate development cases")
        if name == "B1+tools":
            detail = [dict(score.public_row(r), used_tool=r["used_tool"],
                           augmented_input_hash=r["augmented_input_hash"]) for r in rows]
        # The existing paired helper names its treatment arm M. Only the in-memory analysis view is relabelled.
        records.extend(dict(r, system="B1" if name == "B1" else "M") for r in rows)
    result = dict(phase="post-hoc dev only", manifest=score.read(work/"tools"/"manifest.json"),
                  aggregate=score.metrics(detail, None),
                  B1_tools_minus_B1=compare.paired_bootstrap(records, "correct"), rows=detail)
    output.parent.mkdir(exist_ok=True, parents=True)
    score.write(output, result)
    print(result["aggregate"], result["B1_tools_minus_B1"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    p.add_argument("stage", choices=["run", "report"])
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    if args.stage == "run":
        run(args.work)
    else:
        report(args.work, args.output or args.work/"report"/"tools.json")
