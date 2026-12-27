"""Score complete, paired V4 trials from a redacted ledger, without loading a model.

Unlike per-request latency, batch wall time contributes once to throughput. The
offline variants only substitute observed answers and token counts. No elapsed
time is imputed for a batch whose composition would have changed.
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import median

from benchmarks.v3.score import paired

OUT = Path(__file__).resolve().parents[2] / "docs/eval/v4"
ARMS = ("fast", "think", "adaptive")
MODES = ("fast", "think", "tool")
DOMAINS = ("high_school", "calculus", "linear_algebra", "statistics")
LETTERS = tuple("ABCD")
FIELDS = ("id", "group", "domain", "arm", "mode", "prediction", "input_tokens",
          "output_tokens", "latency_ms", "capped", "batch", "batch_ms")


def _corpus(corpus):
    official = corpus is None
    if official:
        from benchmarks.v3.bank.build import assemble
        corpus = assemble()["test"]
    questions = {}
    for question in corpus:
        key = question["id"]
        if not key or key in questions or not question["family"]:
            raise ValueError("Each question needs a unique ID and a family")
        if question["answer"] not in LETTERS or question["domain"] not in DOMAINS:
            raise ValueError(f"Invalid corpus answer or domain for {key}")
        questions[key] = question
    if not questions:
        raise ValueError("Empty corpus")
    if official:
        families = Counter(q["family"] for q in questions.values())
        domains = Counter(q["domain"] for q in questions.values())
        if len(families) != 12 or set(families.values()) != {96} or domains != {k: 288 for k in DOMAINS}:
            raise ValueError("Expected the complete family-disjoint V3 test split")
    return questions


def _index(rows, questions):
    indexed = {arm: {} for arm in ARMS}
    batches = {arm: {} for arm in ARMS}
    for number, source in enumerate(rows, 1):
        # Discard any extra fields, including upstream validity or correctness flags.
        if not isinstance(source, dict) or any(k not in source for k in FIELDS):
            raise ValueError(f"Incomplete ledger row {number}")
        row = {k: source[k] for k in FIELDS}
        key, arm, mode = row["id"], row["arm"], row["mode"]
        if arm not in ARMS or key not in questions or key in indexed[arm]:
            raise ValueError(f"Unknown or duplicate trial at row {number}")
        q = questions[key]
        if (row["group"], row["domain"]) != (q["family"], q["domain"]):
            raise ValueError(f"Family or domain mismatch at row {number}")
        if mode not in MODES or (arm != "adaptive" and arm != mode):
            raise ValueError(f"Unexpected route at row {number}")
        if row["prediction"] not in ("", *LETTERS) or type(row["capped"]) is not bool:
            raise ValueError(f"Invalid prediction or cap flag at row {number}")
        tokens = row["input_tokens"], row["output_tokens"]
        if any(type(n) is not int or n < 0 for n in tokens):
            raise ValueError(f"Invalid token count at row {number}")
        if mode == "tool" and (any(tokens) or row["capped"] or not row["prediction"]):
            raise ValueError(f"Tool route must supply one option without model tokens at row {number}")
        if mode != "tool" and (not tokens[0] or (row["prediction"] and not tokens[1])):
            raise ValueError(f"Missing model tokens at row {number}")
        batch, wall, latency = row["batch"], row["batch_ms"], row["latency_ms"]
        if not isinstance(batch, str) or not batch.strip():
            raise ValueError(f"Invalid batch ID at row {number}")
        if (any(type(t) not in (int, float) or not math.isfinite(t) for t in (wall, latency))
                or wall <= 0 or not 0 <= latency <= wall):
            raise ValueError(f"Invalid timing at row {number}")
        if batches[arm].setdefault(batch, wall) != wall:
            raise ValueError(f"Inconsistent batch time at row {number}")
        row["valid"] = bool(row["prediction"]) and not row["capped"]
        row["correct"] = row["valid"] and row["prediction"] == q["answer"]
        indexed[arm][key] = row
    for arm in ARMS:
        if indexed[arm].keys() != questions.keys():
            raise ValueError(f"Incomplete {arm} arm, expected {len(questions)} trials")
    return indexed, batches


def _metrics(rows, *, measured=True, batches=None):
    n = len(rows)
    correct = sum(r["correct"] for r in rows)
    inputs = sum(r["input_tokens"] for r in rows)
    outputs = sum(r["output_tokens"] for r in rows)
    modes = Counter(r["mode"] for r in rows)
    result = dict(
        n=n, correct=correct, accuracy=round(correct / n, 8),
        invalid=sum(not r["valid"] for r in rows), capped=sum(r["capped"] for r in rows),
        mode_counts={k: modes[k] for k in MODES},
        cot_rate=round(modes["think"] / n, 8), tool_rate=round(modes["tool"] / n, 8),
        truncation_rate=round(sum(r["capped"] for r in rows) / n, 8),
        input_tokens=inputs, output_tokens=outputs, total_tokens=inputs + outputs,
        mean_input_tokens=round(inputs / n, 4), mean_output_tokens=round(outputs / n, 4),
        mean_total_tokens=round((inputs + outputs) / n, 4),
    )
    if measured:
        times = sorted(r["latency_ms"] for r in rows)
        result.update(mean_latency_ms=round(math.fsum(times) / n, 6),
                      p50_latency_ms=round(median(times), 6),
                      p95_latency_ms=times[math.ceil(.95 * n) - 1])
    if batches:
        wall = math.fsum(batches.values())
        sizes = Counter(r["batch"] for r in rows)
        result.update(batches=len(batches), wall_ms=round(wall, 6),
                      batch_sizes=sorted(set(sizes.values())),
                      items_per_second=round(n * 1000 / wall, 8),
                      output_tokens_per_second=round(outputs * 1000 / wall, 8))
    return result


def _replays(observed):
    # Keep the observed tool answers, even if wrong. Other routes substitute the
    # independent baseline attempt for that item and selected mode.
    replays = {}
    for policy in ARMS:
        trials = {}
        for key, route in observed["adaptive"].items():
            mode = route["mode"] if policy == "adaptive" else policy
            trials[key] = route if route["mode"] == "tool" else observed[mode][key]
        replays["tool_" + policy] = trials
    return replays


def _stratify(observed, field):
    # Assign strata once from the adaptive arm. Compare every arm on exactly
    # those IDs, including empty or capped responses and incorrect tool hits.
    strata = {}
    for key, row in observed["adaptive"].items():
        strata.setdefault(row[field], []).append(key)
    return {
        stratum: {arm: _metrics([records[k] for k in keys]) for arm, records in observed.items()}
        for stratum, keys in sorted(strata.items())
    }


def _accuracy_interval(rows):
    # A paired contrast against constant zero gives the family-bootstrap
    # interval for the absolute success percentage, using the same draw rule.
    return paired(sorted((r["group"], r["correct"], False) for r in rows))["ci95_pp"]


def score(rows, corpus=None):
    """Grade three complete arms. Tests can supply a small synthetic corpus."""
    questions = _corpus(corpus)
    observed, batches = _index(rows, questions)
    replays = _replays(observed)
    systems = {**observed, **replays}
    keys = sorted(questions, key=lambda k: (questions[k]["family"], k))
    contrasts = {}
    for target, reference in (
        ("think", "fast"), ("adaptive", "fast"), ("adaptive", "think"),
        ("tool_adaptive", "tool_fast"), ("tool_adaptive", "tool_think"),
        ("adaptive", "tool_adaptive"),
    ):
        a, b = systems[target], systems[reference]
        delta = paired([(questions[k]["family"], a[k]["correct"], b[k]["correct"]) for k in keys])
        delta["output_tokens_delta"] = sum(a[k]["output_tokens"] - b[k]["output_tokens"] for k in keys)
        contrasts[f"{target}_minus_{reference}"] = delta
    # Bind the score to all graded fields, independently of ledger order or platform line endings.
    records = [[observed[arm][k][field] for field in FIELDS] for arm in ARMS for k in keys]
    fingerprint = sha256(json.dumps(records, separators=(",", ":")).encode()).hexdigest()
    arms = {arm: _metrics(list(values.values()), batches=batches[arm])
            for arm, values in observed.items()}
    domains = _stratify(observed, "domain")
    for arm, values in observed.items():
        arms[arm]["accuracy_ci95_pct"] = _accuracy_interval(values.values())
        wall = math.fsum(batches[arm].values())
        for domain, by_arm in domains.items():
            part = by_arm[arm]
            part["accuracy_ci95_pct"] = _accuracy_interval(
                r for r in values.values() if r["domain"] == domain)
            # Mixed-domain waves have no standalone subject time. Contributions
            # share the measured arm clock and add up to its actual throughput.
            part["shared_items_per_second"] = round(part["n"] * 1000 / wall, 8)
            part["shared_output_tokens_per_second"] = round(part["output_tokens"] * 1000 / wall, 8)
    return dict(
        n=len(keys), families=len({q["family"] for q in questions.values()}),
        records_sha256=fingerprint,
        arms=arms, by_domain=domains,
        by_route=_stratify(observed, "mode"),
        paired=contrasts,
        offline={arm: _metrics(list(values.values()), measured=False) for arm, values in replays.items()},
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", type=Path, nargs="?", help="Input JSONL (default: OUT/test_predictions.jsonl)")
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--corpus", type=Path, help="Optional custom corpus in JSONL for smoke checks")
    parser.add_argument("--check", action="store_true", help="Recompute and compare without writing files")
    args = parser.parse_args()

    def lines(path):
        with path.open(encoding="utf8") as stream:
            for line in stream:
                yield json.loads(line)

    scores = score(lines(args.ledger or args.out / "test_predictions.jsonl"),
                   lines(args.corpus) if args.corpus else None)
    target = args.out / "test_scores.json"
    if args.check:
        if scores != json.loads(target.read_text(encoding="utf8")):
            raise SystemExit(f"Scores differ from {target}")
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(scores, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf8")
    for name, arm in scores["arms"].items():
        print(f"{name:>8}  {arm['correct']}/{arm['n']}  {arm['accuracy']:.2%}  "
              f"{arm['output_tokens']:,} output tokens  mean {arm['mean_latency_ms']:.2f} ms  "
              f"P95 {arm['p95_latency_ms']:.2f} ms")


if __name__ == "__main__":
    main()
