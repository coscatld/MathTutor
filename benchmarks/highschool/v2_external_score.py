"""Score pre-frozen local worker records and export text-free public evidence."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re
import statistics

if __package__:
    from .compare import digest, paired_bootstrap
    from .public import step_scores
else:
    from compare import digest, paired_bootstrap
    from public import step_scores

SYSTEMS = ("B0", "B1", "M")
SPLITS = ("dev", "holdout")
HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def write(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False)+"\n", encoding="utf8")


def score_row(item, log, label, system):
    if (any(log.get(k) != item[k] for k in ("id", "task", "split", "group"))
            or log["system"] != system or log["input_hash"] != digest(item["text"])):
        raise ValueError("Mismatched source or prompt")
    is_step = item["task"] == "steps"
    grammar = "[0-9]" if is_step else "[A-D]"
    if not re.fullmatch(grammar, str(label)):
        raise ValueError("Invalid classification target")
    prediction = log["response"]
    valid = log["status"] == "COMPLETED" and bool(re.fullmatch(grammar, prediction))
    return dict(log, valid=valid, correct=valid and prediction == str(label),
                reason="hit" if valid and prediction == str(label) else "wrong" if valid else
                "unparseable" if log["status"] == "COMPLETED" else "failed")


def public_row(row):
    # Keep only facts about the call and outcome. Never export task text, targets or predictions.
    result = {key: row[key] for key in ("id", "split", "task", "group", "system", "status", "input_hash",
                                         "full_seconds", "reason", "valid", "correct")}
    allowed = {"messages_sha256", "status", "input_tokens", "output_tokens", "seconds"}
    result["calls"] = [{k: value for k, value in call.items() if k in allowed} for call in row["calls"]]
    return result


def metrics(rows, labels):
    if not rows:
        raise ValueError("No observations")
    elapsed = sorted(r["full_seconds"] for r in rows)
    calls = [c for r in rows for c in r["calls"]]
    result = dict(n=len(rows), groups=len({r["group"] for r in rows}),
                  hits=sum(r["correct"] for r in rows), attempted=sum(r["valid"] for r in rows),
                  outcomes=dict(Counter(r["reason"] for r in rows)),
                  no_call=sum(not r["calls"] for r in rows),
                  full_s=dict(p50=statistics.median(elapsed), p95=elapsed[math.ceil(.95*len(rows))-1]),
                  fee_api=0, calls=len(calls),
                  tokens={side: sum(c[side] for c in calls) if all(side in c for c in calls) else None
                          for side in ("input_tokens", "output_tokens")})
    if rows[0]["task"] == "steps" and labels is not None:
        strict = step_scores([(labels[r["id"]], r["response"] if r["valid"] else "") for r in rows])
        compat = step_scores([(labels[r["id"]], r.get("compat", "")) for r in rows])
        result["strict"] = {key: strict[key] for key in ("first_error", "false_positive", "unparsable")}
        result["compat"] = {key: compat[key] for key in ("f1_micro", "f1_macro", "f1_weighted")}
    return result


def compare_split(rows, labels):
    out = {}
    for task in ("derivative", "solid", "exam", "steps"):
        subset = [r for r in rows if r["task"] == task or task == "exam" and r["task"] != "steps"]
        out[task] = {s: metrics([r for r in subset if r["system"] == s], labels) for s in SYSTEMS}
        for baseline in ("B1", "B0"):
            out[task]["M_minus_"+baseline] = paired_bootstrap(subset, "correct", baseline)
    return out


def audit_public(folder):
    """Recompute all metrics not requiring private targets from the published evidence."""
    rows = [json.loads(line) for line in (folder/"outcomes.jsonl").read_text(encoding="utf8").splitlines()]
    summary = read(folder/"summary.json")
    groups, identity = {}, {}
    for row in rows:
        reason = row["reason"]
        if (row != public_row(row) or row["split"] not in SPLITS or row["system"] not in SYSTEMS or
                reason not in {"hit", "wrong", "unparseable", "failed"} or
                row["valid"] != (reason in {"hit", "wrong"}) or row["correct"] != (reason == "hit") or
                groups.setdefault(row["group"], row["split"]) != row["split"]):
            raise ValueError("Invalid public record")
        source = (row["task"], row["group"], row["split"], row["input_hash"])
        if identity.setdefault(row["id"], source) != source:
            raise ValueError("Systems saw different inputs")
    for split in SPLITS:
        part = [r for r in rows if r["split"] == split]
        for qid in {r["id"] for r in part}:
            if Counter(r["system"] for r in part if r["id"] == qid) != Counter(SYSTEMS):
                raise ValueError("Missing or duplicate paired observations")
        reduced = compare_split(part, None)
        for task, expected in reduced.items():
            for key, metrics_ in expected.items():
                recorded = summary[split][task][key]
                if any(recorded[k] != v for k, v in metrics_.items()):
                    raise ValueError("Summary and evidence disagree")
    return len(rows)


def load_rows(sources, labels, folder):
    if len(sources) != len(labels) or {r["id"] for r in sources} != set(labels):
        raise ValueError("Inputs and keys must have identical, unique IDs")
    groups = {}
    for q in sources:
        if q["split"] not in SPLITS or groups.setdefault(q["group"], q["split"]) != q["split"]:
            raise ValueError("Unknown or crossed partition")
    all_rows, versions, products = {}, {}, {}
    template = None
    for split in SPLITS:
        tasks = [q for q in sources if q["split"] == split]
        records = []
        for system in SYSTEMS:
            ident = f"{system}-{split}"
            spec = read(folder/f"{ident}.json")
            common = {k: v for k, v in spec.items() if k not in ("product", "data")}
            if template is not None and common != template or spec["data"] != digest(tasks):
                raise ValueError("Mixed models, protocols or input splits")
            template = common
            if products.setdefault(system, spec["product"]) != spec["product"]:
                raise ValueError("Product changed after the development split")
            versions[ident] = spec
            source_logs = (folder/f"{ident}.jsonl").read_text(encoding="utf8").splitlines()
            logs = [json.loads(line) for line in source_logs]
            if Counter(r["id"] for r in logs) != Counter(r["id"] for r in tasks):
                raise ValueError("Missing, duplicate or extra predictions")
            by_id = {r["id"]: r for r in logs}
            for item in tasks:
                qid = item["id"]
                records.append(score_row(item, by_id[qid], labels[qid], system))
        all_rows[split] = records
    return all_rows, versions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private", type=Path)
    parser.add_argument("records", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    sources, gold = read(args.private/"inputs.json"), read(args.private/"gold.json")
    rows, versions = load_rows(sources, gold, args.records)
    scores = {split: compare_split(values, gold) for split, values in rows.items()}
    results = [public_row(row) for values in rows.values() for row in values]
    args.output.mkdir(exist_ok=True, parents=True)
    write(args.output/"summary.json", scores)
    write(args.output/"versions.json", dict(runs=versions, draws=10000, seed=0, paired_by="group",
                                          scorer={f: digest((HERE/f).read_bytes()) for f in
                                                  ("v2_external_score.py", "public.py", "compare.py")}))
    with (args.output/"outcomes.jsonl").open("w", encoding="utf8") as handle:
        for row in results:
            print(json.dumps(row, ensure_ascii=False), file=handle)
    print(len(results), "evaluated records")


if __name__ == "__main__":
    main()
