"""Calibrate a tool-first Qwen3-4B router from paired *development* results.

Example: python -m benchmarks.v4.calibrate build/v4/dev_pairs.jsonl
Use --check to recompute and compare the policy, report and OOF ledger.

The six partitions are formed by sorting salted family hashes, then taking the
rank modulo six. Each outer fold is entirely absent from both the score model
and the threshold selection for that fold. The other five folds furnish the
inner out-of-fold (OOF) scores. A separate six-fold pass on all development
rows selects the shipping threshold, then the coefficients use all available
non-tool development examples. Only the nested score estimates transfer to
unseen families without having used those same families to select a threshold.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import json
from math import fsum, isfinite, sqrt
from pathlib import Path
import tempfile

from mathtutor.application.adaptive_reasoning import FEATURE_NAMES, VERSION, features, score

FOLDS = 6
SALT = "mathtutor-v4-fold1:"
RIDGE = 0.5
THRESHOLDS = tuple(i / 100 for i in range(-100, 102))
LETTERS = ("A", "B", "C", "D")
MODES = ("tool", "fast", "think")


@dataclass(frozen=True)
class Outcome:
    correct: bool
    tokens: int
    model_ms: float


@dataclass(frozen=True)
class Pair:
    id: str
    group: str
    vector: tuple[int, ...]
    tool: Outcome | None
    fast: Outcome
    think: Outcome


def _outcome(trial: dict, gold: str) -> Outcome:
    letter, tokens, ms = trial["prediction"], trial["output_tokens"], trial["latency_ms"]
    if letter not in (*LETTERS, "") or type(tokens) is not int or tokens < 0:
        raise ValueError("Invalid prediction or output_tokens")
    if type(ms) not in (float, int) or not isfinite(ms) or ms < 0:
        raise ValueError("Invalid latency_ms")
    return Outcome(letter == gold, tokens, float(ms))


def _pairs(payload: bytes) -> list[Pair]:
    pairs = []
    texts = set()
    for line in payload.decode("utf-8").splitlines():
        row = json.loads(line)
        if row["split"] != "dev":
            raise ValueError("Only dev rows may enter calibration")
        item_id, group, text = row["id"], row["group"], row["text"]
        if not all(isinstance(v, str) and v.strip() for v in (item_id, group, text)):
            raise ValueError("Missing id, group or problem")
        if text in texts:
            raise ValueError("Duplicate problem")
        texts.add(text)
        gold, tool = row["gold"], row["tool"]
        if gold not in LETTERS or tool not in (*LETTERS, ""):
            raise ValueError("Invalid gold or exact-tool output")
        pairs.append(Pair(item_id, group, features(text),
                          Outcome(tool == gold, 0, 0.0) if tool else None,
                          _outcome(row["fast"], gold), _outcome(row["think"], gold)))
    sizes = Counter(p.group for p in pairs)
    if len(sizes) != 36 or set(sizes.values()) != {96} or len({p.id for p in pairs}) != 3456:
        raise ValueError("Expected 3,456 unique dev ids in 36 families of 96")
    return sorted(pairs, key=lambda p: p.id)


def _partition(rows):
    groups = sorted({p.group for p in rows}, key=lambda g: sha256((SALT + g).encode()).digest())
    return {g: i % FOLDS for i, g in enumerate(groups)}


def _fit(rows) -> dict:
    """Minimize mean squared error + RIDGE * ||weights||², with free bias."""
    # Tool decisions never use the score, even when a tool prediction is wrong.
    unserved = [p for p in rows if p.tool is None]
    policy = dict(version=VERSION, features=list(FEATURE_NAMES), fit_n=len(unserved))
    if not unserved:
        return dict(policy, intercept=0.0, weights=[0.0] * len(FEATURE_NAMES))
    n = len(unserved)
    y = [int(p.think.correct) - int(p.fast.correct) for p in unserved]
    bias = fsum(y) / n
    columns = list(zip(*(p.vector for p in unserved), strict=True))
    means = [fsum(col) / n for col in columns]
    scales = [max(1.0, sqrt(fsum((x - m) ** 2 for x in col) / n))
              for col, m in zip(columns, means)]
    z = [[(x - m) / scale for x in col] for col, m, scale in zip(columns, means, scales)]

    # Eight features. Positive ridge makes the Gram matrix positive definite.
    # Use fixed-order arithmetic so regeneration needs no platform-specific BLAS.
    matrix = []
    for i, a in enumerate(z):
        gram = [fsum(x * v for x, v in zip(a, b)) / n for b in z]
        gram[i] += RIDGE
        matrix.append(gram + [fsum(x * (v - bias) for x, v in zip(a, y)) / n])
    for i, row in enumerate(matrix):
        pivot = row[i]
        row[:] = [x / pivot for x in row]
        for j, other in enumerate(matrix):
            if i != j:
                other[:] = [v - other[i] * x for v, x in zip(other, row)]
    weights = [round(row[-1] / s, 10) for row, s in zip(matrix, scales)]
    intercept = round(bias - fsum(w * m for w, m in zip(weights, means)), 10)
    return dict(policy, weights=weights, intercept=intercept)


def _scores(rows, model):
    return {p.id: score(p.vector, model) for p in rows if p.tool is None}


def _mode(p, scores, threshold):
    return "tool" if p.tool is not None else "think" if scores[p.id] >= threshold else "fast"


def _metrics(n, correct, tokens, decisions):
    return dict(n=n, correct=correct, accuracy=round(correct / n, 8),
                output_tokens=tokens, mean_output_tokens=round(tokens / n, 6),
                decisions={mode: decisions[mode] for mode in MODES})


def _summary(rows, choose):
    modes = [choose(p) for p in rows]
    trials = [getattr(p, mode) for p, mode in zip(rows, modes)]
    result = _metrics(len(rows), sum(r.correct for r in trials), sum(r.tokens for r in trials),
                      Counter(modes))
    # A replay of model service times, not a measurement of live routed latency.
    result["mean_replayed_model_ms"] = round(fsum(r.model_ms for r in trials) / len(rows), 6)
    return result


def _curve(rows, scores):
    """Start with tool + fast, then add rows in descending order of predicted gain."""
    base = _summary(rows, lambda p: "tool" if p.tool is not None else "fast")
    correct, tokens = base["correct"], base["output_tokens"]
    counts = base["decisions"]
    ordered = sorted((p for p in rows if p.tool is None), key=lambda p: -scores[p.id])
    curve = []
    i = 0
    for threshold in reversed(THRESHOLDS):
        while i < len(ordered) and scores[ordered[i].id] >= threshold:
            p = ordered[i]
            correct += int(p.think.correct) - int(p.fast.correct)
            tokens += p.think.tokens - p.fast.tokens
            counts["think"] += 1
            counts["fast"] -= 1
            i += 1
        curve.append(dict(threshold=threshold, **_metrics(len(rows), correct, tokens, counts)))
    return curve[::-1]


def _select(rows, partition):
    scores = {}
    for fold in sorted({partition[p.group] for p in rows}):
        train = [p for p in rows if partition[p.group] != fold]
        held = [p for p in rows if partition[p.group] == fold]
        scores.update(_scores(held, _fit(train)))
    model = _fit(rows)
    refit = _scores(rows, model)
    curve = _curve(rows, scores)
    cap = sum(p.think.tokens for p in rows) // 2
    for point, check in zip(curve, _curve(rows, refit), strict=True):
        point["refit_output_tokens"] = check["output_tokens"]
        point["feasible"] = max(point["output_tokens"], check["output_tokens"]) <= cap
    best = max((p for p in curve if p["feasible"]),
               key=lambda p: (p["correct"], -p["output_tokens"], p["threshold"]), default=None)
    return model, scores, curve, best


def calibrate(payload: bytes) -> tuple[dict, list[dict]]:
    rows = _pairs(payload)
    partition = _partition(rows)
    digest = sha256(payload).hexdigest()
    folds, held_modes = [], {}
    for fold in range(FOLDS):
        train = [p for p in rows if partition[p.group] != fold]
        held = [p for p in rows if partition[p.group] == fold]
        model, _, _, selected = _select(train, partition)
        part = dict(fold=fold, held_groups=sorted(g for g, v in partition.items() if v == fold),
                    train_n=len(train), calibration_token_cap=sum(p.think.tokens for p in train) // 2,
                    selected=selected)
        if selected is not None:
            scores = _scores(held, model)
            held_modes.update({p.id: _mode(p, scores, selected["threshold"]) for p in held})
            part["held"] = _summary(held, lambda p: held_modes[p.id])
        folds.append(part)

    model, scores, sweep, selected = _select(rows, partition)
    refs = {}
    for name in ("fast", "think"):
        refs[name] = _summary(rows, lambda p: name)
        refs["tool_" + name] = _summary(rows, lambda p: "tool" if p.tool is not None else name)
    report = dict(
        input_sha256=digest, n=len(rows), families=len(partition), references=refs,
        calibration_token_cap=refs["think"]["output_tokens"] // 2,
        protocol=dict(
            partition=f"Rank SHA256('{SALT}' + group) modulo {FOLDS}. Outer fold excluded from all inner fits.",
            target="Think correct minus fast correct on non-tool rows. Estimated gain clipped to [-1, 1].",
            ridge=RIDGE, threshold_rule="think if score >= threshold after exact tools",
            constraint="Both OOF and refitted output totals <= 50% of bare think on calibration rows.",
            selection="Max OOF correct, then min OOF output tokens, then max threshold.",
            latency="Replayed mean excludes tool and router overhead. Tool rows contribute zero.",
        ),
        folds=folds, sweep=sweep, selected=selected,
    )
    if selected is None or len(held_modes) != len(rows):
        report["status"] = "infeasible"
        return report, []
    threshold = selected["threshold"]
    report["policy"] = dict(model, input_sha256=digest, threshold=threshold)
    report["status"] = "frozen"
    report["nested"] = _summary(rows, lambda p: held_modes[p.id])
    refit = _scores(rows, model)
    report["refit"] = _summary(rows, lambda p: _mode(p, refit, threshold))
    ledger = []
    for p in rows:
        mode = held_modes[p.id]
        outcome = getattr(p, mode)
        ledger.append(dict(id=p.id, group=p.group, fold=partition[p.group], score=scores.get(p.id),
                           selected_mode=_mode(p, scores, threshold), nested_mode=mode,
                           nested_correct=outcome.correct, nested_output_tokens=outcome.tokens))
    return report, ledger


def _write(path: Path, data: bytes, check: bool):
    if check:
        # Git on Windows can check the text artifacts out as CRLF.
        if not path.is_file() or path.read_bytes().replace(b"\r\n", b"\n") != data:
            raise ValueError(f"Missing or stale calibration artifact: {path}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    staged = Path(temporary.name)
    try:
        with temporary:
            temporary.write(data)
        staged.replace(path)
    finally:
        staged.unlink(missing_ok=True)


def _json(value, *, indent=2):
    return (json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                       indent=indent, separators=(",", ": ") if indent else (",", ":")) + "\n").encode()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pairs", type=Path)
    parser.add_argument("--report", type=Path, default=Path("docs/eval/v4/calibration.json"))
    parser.add_argument("--oof", type=Path, default=Path("docs/eval/v4/calibration_oof.jsonl"))
    parser.add_argument("--policy", type=Path, default=Path("src/mathtutor/question_bank/v4_policy.json"))
    parser.add_argument("--check", action="store_true", help="Recompute and compare without writing")
    args = parser.parse_args(argv)
    if len({p.resolve() for p in (args.pairs, args.report, args.oof, args.policy)}) != 4:
        parser.error("Calibration input and outputs require distinct paths")
    report, ledger = calibrate(args.pairs.read_bytes())
    _write(args.report, _json(report), args.check)
    if report["status"] != "frozen":
        raise SystemExit("No feasible calibration threshold in one or more splits. Policy not written.")
    _write(args.oof, b"".join(_json(row, indent=None) for row in ledger), args.check)
    _write(args.policy, _json(report["policy"]), args.check)
    print(json.dumps({k: report[k] for k in ("input_sha256", "selected", "nested", "refit")}))


if __name__ == "__main__":
    main()
