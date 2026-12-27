"""Grade both short-answer conditions from one Qwen completion per test item."""
from collections import Counter

from benchmarks.highschool.compare import digest
from benchmarks.v3.format_audit import final_choice
from benchmarks.v3.full_reason import BUDGET, messages, prepare
from benchmarks.v3.reason import letter
from benchmarks.v3.score import load, read, save, save_lines, summarize

DOMAINS = ("high_school", "calculus", "linear_algebra", "statistics")


def compact(task, response, solver):
    """Record the decision before any answer key is opened."""
    assert solver["input_hash"] == digest(task["text"])
    assert solver["status"] == "COMPLETED" and not solver["calls"]
    assert solver["response"] in ("", "A", "B", "C", "D")
    assert response["message_sha"] == digest(messages(task))
    assert 0 <= response["tokens"] <= BUDGET and response["capped"] == (response["tokens"] == BUDGET)
    raw = "" if response["capped"] else response["raw"]
    return dict(id=task["id"], task=task["task"], group=task["group"], tool=solver["response"],
                strict=letter(raw), explicit=final_choice(raw), capped=response["capped"],
                tokens=response["tokens"], output_sha=digest(response["raw"]))


def aggregate(rows, gold, initial_ids):
    assert len(rows) == len(gold) == 1152 and {r["id"] for r in rows} == set(gold)
    assert Counter(r["task"] for r in rows) == {name: 288 for name in DOMAINS}
    assert len(initial_ids) == 96 and set(initial_ids) < set(gold)
    result = {}
    for key, table in [("explicit", "test"), ("strict", "strict")]:
        trials = []
        for row in rows:
            for arm in ("qwen", "v3"):
                local = arm == "v3" and bool(row["tool"])
                choice = row["tool"] if local else row[key]
                trials.append(dict(id=row["id"], task=row["task"], group=row["group"], system=arm,
                                   calls=int(not local), valid=bool(choice), ok=choice == gold[row["id"]],
                                   capped=not local and row["capped"], prediction=choice))
        if key == "explicit":
            additional = [r for r in trials if r["id"] not in initial_ids]
            assert len(additional) == 2112 and set(Counter(r["group"] for r in additional).values()) == {176}
            result["additional"] = summarize(additional, ["qwen", "v3"], "qwen")
        result[table] = {}
        for name in ("overall", *DOMAINS):
            subset = [r for r in trials if name == "overall" or r["task"] == name]
            score = summarize(subset, ["qwen", "v3"], "qwen")
            for arm, metrics in score["arms"].items():
                system = [r for r in subset if r["system"] == arm]
                metrics["capped"] = sum(r["capped"] for r in system)
                metrics["choices"] = dict(Counter(r["prediction"] or "invalid" for r in system))
            result[table][name] = score
    return result


def run():
    tasks, initial, more = prepare()
    manifest = load("full-reason.manifest")
    assert manifest["initial"] == digest(initial) and manifest["data"] == digest(tasks)
    assert manifest["messages"] == digest([messages(q) for q in tasks])
    qwen = {**initial, **read("more-qwen", [q["id"] for q in more])}
    solver = read("bank-solver", qwen)
    rows = [compact(q, qwen[q["id"]], solver[q["id"]]) for q in tasks]
    scores = aggregate(rows, load("bank.keys"), initial)
    save_lines("full_reason_predictions.jsonl", rows)
    save("full_reason_scores.json", dict(**scores, manifest=manifest))
    for name, outcome in scores["test"].items():
        print(name, outcome["arms"]["qwen"]["correct"], outcome["arms"]["v3"]["correct"])
    print(scores["test"]["overall"], scores["strict"]["overall"])


if __name__ == "__main__":
    run()
