"""Build blinded inputs and restore the development pairs only after inference."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from benchmarks.v3.bank.build import assemble, serialize
from benchmarks.v3.freeze import prompt
from mathtutor.application.choice_math import solve_choice

WORK = Path("build/v4")
PUBLIC = Path("docs/eval/v4")
POLICY = Path("src/mathtutor/question_bank/v4_policy.json")
BANK = Path("docs/eval/v3/bank.json")
PLAN = Path("benchmarks/v4/protocol.json")


def digest(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode("utf8")).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def lines(rows):
    return "".join(canonical(r) + "\n" for r in rows).encode("utf8")


def read_lines(path):
    return [json.loads(row) for row in path.read_text(encoding="utf8").splitlines()]


def corpus(split):
    # The two SHA-256 values are those of the previously published V3 dataset.
    manifest = json.loads(BANK.read_text(encoding="utf8"))["splits"][split]
    data = assemble()[split]
    if digest(serialize(data)) != manifest["sha256"] or len(data) != manifest["rows"]:
        raise ValueError("Unrecognized benchmark version")
    return sorted(data, key=lambda q: digest("mt4-paired-v1:" + q["id"]))


def blinded(q):
    return {"id":q["id"], "text":prompt(q)}


def prepare(split):
    if split == "test" and not (PUBLIC/"freeze.json").exists():
        raise RuntimeError("Freeze the threshold before preparing test inference")
    WORK.mkdir(parents=True, exist_ok=True)
    payload = lines(blinded(q) for q in corpus(split))
    (WORK/f"{split}.jsonl").write_bytes(payload)
    print(split, len(payload.splitlines()), digest(payload))


def dev_pairs(rows):
    """Reconstruct exact calibration input from public, answer-free predictions."""
    by_key = {(r["id"],r["arm"]): r for r in rows}
    dev = corpus("dev")
    if len(by_key) != len(rows) or len(rows) != 2*len(dev):
        raise ValueError("Need one fast and one thinking prediction per dev question")
    for q in dev:
        uid, text = q["id"], prompt(q)
        pair = dict(id=uid, split="dev", group=q["family"], text=text,
                    gold=q["answer"], tool=solve_choice(text) or "")
        for arm in ("fast", "think"):
            r = by_key[uid, arm]
            if r["group"] != q["family"] or r["domain"] != q["domain"] or r["mode"] != arm:
                raise ValueError("Development record mismatch")
            pair[arm] = {field:r[field] for field in ("prediction","output_tokens","latency_ms")}
        yield pair


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("dev", "test", "pairs"))
    args = parser.parse_args()
    if args.action == "pairs":
        WORK.mkdir(parents=True, exist_ok=True)
        pairs = lines(dev_pairs(read_lines(PUBLIC/"dev_predictions.jsonl")))
        (WORK/"dev_pairs.jsonl").write_bytes(pairs)
        print(len(pairs.splitlines()), digest(pairs))
    else:
        prepare(args.action)
