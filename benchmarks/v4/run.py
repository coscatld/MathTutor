"""One lock, atomic checkpoints, deterministic job order and no cross-item context."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from benchmarks.v4.data import PLAN, POLICY, PUBLIC, WORK, canonical, digest, read_lines
from benchmarks.v4.runtime import DEFAULT_MODEL, REVISION, LocalQwen
from mathtutor.application.reasoning_contract import FAST_TOKENS, THINK_TOKENS, TEMP, TOP_K, TOP_P

BASE_SOURCES = [
    "benchmarks/v4/runtime.py", "benchmarks/v4/run.py", "benchmarks/v4/data.py",
    "src/mathtutor/application/reasoning_contract.py", "src/mathtutor/application/choice_math.py",
    "src/mathtutor/application/complex_choice.py", "src/mathtutor/application/bounded_calculus.py",
]
ROUTER = "src/mathtutor/application/adaptive_reasoning.py"


def normalized_hash(path):
    return digest(Path(path).read_text(encoding="utf8"))


def atomic(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes((canonical(data) + "\n").encode("utf8"))
    os.replace(tmp, path)


def jobs(split, n, plan):
    width = plan[split]["wave"]
    arms = plan[split]["arms"]
    if n % width or n != plan[split]["n"]:
        raise ValueError("Expected the entire frozen split, with complete waves")
    for b in range(n // width):
        shift = b % len(arms)
        for arm in arms[shift:]+arms[:shift]:
            yield b, arm, slice(b*width, (b+1)*width), plan["seed"]+b


def verify_inputs(split, inputs, plan):
    if split not in ("dev", "test") or len(inputs) != plan[split]["n"]:
        raise ValueError("Incorrect split or denominator")
    if (len({r["id"] for r in inputs}) != len(inputs) or
            not all(set(q) == {"id", "text"} for q in inputs)):
        raise ValueError("Expect unique, blinded tasks")
    constants = (REVISION, FAST_TOKENS, THINK_TOKENS, TEMP, TOP_K, TOP_P)
    if constants != tuple(plan[k] for k in ("revision","fast_tokens","think_tokens","temperature","top_k","top_p")):
        raise ValueError("Code and protocol differ")


def frozen(split, data_file):
    if split == "dev":
        if digest(data_file.read_bytes()) != json.loads(PLAN.read_text())["dev"]["blinded_sha256"]:
            raise ValueError("Development data changed")
        return None
    snap = json.loads((PUBLIC/"freeze.json").read_text(encoding="utf8"))
    if any(normalized_hash(name) != sha for name,sha in snap["files"].items()):
        raise RuntimeError("Frozen files changed, stop")
    if digest(data_file.read_bytes()) != snap["test_blinded_sha256"]:
        raise RuntimeError("Test prompts changed")
    return json.loads(POLICY.read_text(encoding="utf8"))


def manifest(split, engine, data_file):
    files = [*BASE_SOURCES, str(PLAN)]
    if split == "test":
        files.extend([ROUTER, str(POLICY), str(PUBLIC/"freeze.json")])
    return dict(split=split, environment=engine.env, input_sha256=digest(data_file.read_bytes()),
                sources={s:normalized_hash(s) for s in files})


def validate_wave(rows, subset, arm):
    if [r["id"] for r in rows] != [q["id"] for q in subset]:
        raise ValueError("Incomplete or reordered wave")
    for r in rows:
        if r["arm"] != arm or r["mode"] not in (("fast","think","tool") if arm=="adaptive" else (arm,)):
            raise ValueError("Arm mismatch")
        if r["prediction"] not in ("", "A","B","C","D") or (r["capped"] and r["prediction"]):
            raise ValueError("Invalid option or partial answer")
        bound = {"fast":FAST_TOKENS, "think":THINK_TOKENS, "tool":0}[r["mode"]]
        if not (0 <= r["output_tokens"] <= bound and 0 <= r["latency_ms"] <= r["batch_ms"]):
            raise ValueError("Invalid timing or budget")
        if r["mode"] == "tool":
            if r["input_tokens"] or r["capped"] or not r["prediction"]:
                raise ValueError("Expected an exact answer without inference")
        elif not (0 < r["input_tokens"] <= 8192 and r["capped"] == (r["output_tokens"] == bound)):
            raise ValueError("Invalid model usage")


def run(split, path):
    import fcntl
    data_file = WORK/f"{split}.jsonl"
    plan = json.loads(PLAN.read_text(encoding="utf8"))
    tasks = read_lines(data_file)
    verify_inputs(split, tasks, plan)
    policy = frozen(split, data_file)
    folder = WORK/split
    folder.mkdir(parents=True, exist_ok=True)
    with (WORK/"active.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        engine = LocalQwen(path, plan)
        expected = manifest(split, engine, data_file)
        meta = folder/"manifest.json"
        if meta.exists():
            if json.loads(meta.read_text(encoding="utf8")) != expected:
                raise RuntimeError("Checkpoint provenance has changed")
        elif list(folder.glob("*.json")):
            raise RuntimeError("Orphaned files")
        else:
            atomic(meta, expected)
        engine.warm()
        schedule = list(jobs(split, len(tasks), plan))
        for index, (b,arm,part,seed) in enumerate(schedule,1):
            batch = f"{split}-{b:03d}"
            target = folder/f"{batch}-{arm}.json"
            if target.exists():
                old = json.loads(target.read_text())
                validate_wave(old["rows"], tasks[part], arm)
                if old["seed"] != seed or old["manifest"] != digest(canonical(expected)):
                    raise RuntimeError("Checkpoint mismatch")
                continue
            if manifest(split, engine, data_file) != expected:
                raise RuntimeError("Source changed during inference")
            rows, wall, peak = engine.run(tasks[part], arm, seed, policy)
            for r in rows:
                r.update(batch=batch, batch_ms=round(wall,6))
            validate_wave(rows, tasks[part], arm)
            atomic(target, dict(rows=rows, peak=peak, seed=seed, manifest=digest(canonical(expected))))
            print(f"{index}/{len(schedule)} {batch} {arm} {len(rows)} rows, "
                  f"{sum(r['output_tokens'] for r in rows)} tokens, "
                  f"{sum(r['capped'] for r in rows)} capped, {wall/1000:.1f}s, {peak/1e9:.2f}GB",
                  flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("split", choices=["dev","test"])
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    args = parser.parse_args()
    run(args.split, args.model)
