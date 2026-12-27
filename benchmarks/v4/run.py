"""One lock, atomic checkpoints, deterministic job order and no cross-item context."""
from __future__ import annotations

import argparse
from contextlib import contextmanager, nullcontext
import json
import math
import os
import sys
import time
from pathlib import Path

from benchmarks.v4.data import PLAN, POLICY, PUBLIC, WORK, canonical, digest, read_lines
from benchmarks.v4.cuda import REVISION as GGUF_REVISION, SERVER, cuda_engine
from benchmarks.v4.runtime import DEFAULT_MODEL, REVISION, LocalQwen
from mathtutor.application.reasoning_contract import FAST_TOKENS, THINK_TOKENS, TEMP, TOP_K, TOP_P

BASE_SOURCES = [
    "benchmarks/v4/cuda.py", "benchmarks/v4/runtime.py", "benchmarks/v4/run.py", "benchmarks/v4/data.py",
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


@contextmanager
def exclusive(path):
    """A kernel lock is released on process exit, including abnormal exits."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as lock:
        if os.name == "nt":
            import msvcrt
            if lock.tell() == 0:
                lock.write(b"0")
                lock.flush()
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def jobs(split, n, plan):
    width = plan[split]["wave"]
    arms = plan[split]["arms"]
    if n % width or n != plan[split]["n"]:
        raise ValueError("Expected the entire frozen split, with complete waves")
    for b in range(n // width):
        shift = b % len(arms)
        for arm in arms[shift:]+arms[:shift]:
            yield b, arm, slice(b*width, (b+1)*width), plan["seed"]+b


def load_plan(backend=None):
    plan = json.loads(PLAN.read_text(encoding="utf8"))
    if backend == "mlx":
        plan.update(backend="mlx", **plan["mlx"])
        for split in ("dev", "test"):
            plan[split]["wave"] = plan["concurrency"]
    elif backend not in (None, "cuda"):
        raise ValueError("Unknown inference backend")
    return plan


def source_files(split):
    files = [*BASE_SOURCES, PLAN.as_posix()]
    if split == "test":
        files.extend([ROUTER, POLICY.as_posix(), (PUBLIC/"freeze.json").as_posix()])
    return files


def verify_inputs(split, inputs, plan):
    if split not in ("dev", "test") or len(inputs) != plan[split]["n"]:
        raise ValueError("Incorrect split or denominator")
    if (len({r["id"] for r in inputs}) != len(inputs) or
            not all(set(q) == {"id", "text"} for q in inputs)):
        raise ValueError("Expect unique, blinded tasks")
    if plan["backend"] == "cuda" and plan["concurrency"] != plan[split]["wave"]:
        raise ValueError("CUDA uses one slot per question")
    revision = {"cuda": GGUF_REVISION, "mlx": REVISION}[plan["backend"]]
    constants = (revision, FAST_TOKENS, THINK_TOKENS, TEMP, TOP_K, TOP_P)
    if constants != tuple(plan[k] for k in ("revision","fast_tokens","think_tokens","temperature","top_k","top_p")):
        raise ValueError("Code and protocol differ")


def frozen(split, data_file):
    if split == "dev":
        if digest(data_file.read_bytes()) != load_plan()["dev"]["blinded_sha256"]:
            raise ValueError("Development data changed")
        return None
    snap = json.loads((PUBLIC/"freeze.json").read_text(encoding="utf8"))
    required = set(source_files("dev")) | {ROUTER, POLICY.as_posix(), "benchmarks/v4/calibrate.py",
                                         (PUBLIC/"dev_manifest.json").as_posix()}
    if not required.issubset(snap["files"]) or any(
            normalized_hash(name) != sha for name, sha in snap["files"].items()):
        raise RuntimeError("Frozen files changed, stop")
    if digest(data_file.read_bytes()) != snap["test_blinded_sha256"]:
        raise RuntimeError("Test prompts changed")
    policy = json.loads(POLICY.read_text(encoding="utf8"))
    if policy["threshold"] != snap["threshold"]:
        raise RuntimeError("Threshold changed")
    return policy


def manifest(split, engine, data_file):
    files = source_files(split)
    return dict(split=split, environment=engine.env, input_sha256=digest(data_file.read_bytes()),
                sources={s:normalized_hash(s) for s in files})


def validate_wave(rows, subset, arm):
    if [r["id"] for r in rows] != [q["id"] for q in subset]:
        raise ValueError("Incomplete or reordered wave")
    for r in rows:
        allowed = {"id", "arm", "mode", "prediction", "input_tokens", "output_tokens",
                   "capped", "latency_ms", "batch_ms", "batch", "domain", "group"}
        if (set(r) - allowed or type(r["capped"]) is not bool or
                any(type(r[k]) is not int for k in ("input_tokens", "output_tokens")) or
                any(type(r[k]) not in (int, float) or not math.isfinite(r[k])
                    for k in ("latency_ms", "batch_ms")) or r["batch_ms"] <= 0):
            raise ValueError("Unexpected fields, counts or timings")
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


def run(split, path=None, *, backend=None, server=SERVER):
    data_file = WORK/f"{split}.jsonl"
    plan = load_plan(backend)
    tasks = read_lines(data_file)
    verify_inputs(split, tasks, plan)
    folder = WORK/split
    with exclusive(WORK/"active.lock"):
        policy = frozen(split, data_file)
        if split == "dev" and ((PUBLIC/"freeze.json").exists() or (WORK/"test").exists()):
            raise RuntimeError("Cannot restart development after freezing")
        with (cuda_engine(plan, path, server) if plan["backend"] == "cuda" else
              nullcontext(LocalQwen(path or DEFAULT_MODEL, plan))) as engine:
            if split == "test":
                dev = json.loads((PUBLIC/"dev_manifest.json").read_text(encoding="utf8"))
                if dev["environment"] != engine.env:
                    raise RuntimeError("Test engine differs from frozen development environment")
            folder.mkdir(parents=True, exist_ok=True)
            execute(split, folder, engine, plan, tasks, data_file, policy)


def execute(split, folder, engine, plan, tasks, data_file, policy):
    expected = manifest(split, engine, data_file)
    fingerprint = digest(canonical(expected))
    meta = folder/"manifest.json"
    if meta.exists():
        if json.loads(meta.read_text(encoding="utf8")) != expected:
            raise RuntimeError("Checkpoint provenance has changed")
    elif list(folder.glob("*.json")):
        raise RuntimeError("Orphaned files")
    else:
        atomic(meta, expected)
    schedule = list(jobs(split, len(tasks), plan))
    warmed = False
    for index, (b, arm, part, seed) in enumerate(schedule, 1):
        batch = f"{split}-{b:03d}"
        target = folder/f"{batch}-{arm}.json"
        if target.exists():
            old = json.loads(target.read_text(encoding="utf8"))
            validate_wave(old["rows"], tasks[part], arm)
            if (old["seed"] != seed or old["manifest"] != fingerprint or
                    any(r["batch"] != batch for r in old["rows"])):
                raise RuntimeError("Checkpoint mismatch")
            continue
        if not warmed:
            print(f"{split}: {index-1} verified checkpoints, warming up", flush=True)
            engine.warm()
            warmed = True
        if manifest(split, engine, data_file) != expected:
            raise RuntimeError("Source changed during inference")
        rows, wall, peak = engine.run(tasks[part], arm, seed, policy)
        for r in rows:
            r.update(batch=batch, batch_ms=round(wall, 6))
        validate_wave(rows, tasks[part], arm)
        atomic(target, dict(rows=rows, peak=peak, seed=seed, manifest=fingerprint))
        print(time.strftime("%Y-%m-%d %H:%M:%S"),
              f"{index}/{len(schedule)} {batch} {arm} {len(rows)} rows, "
              f"{sum(r['output_tokens'] for r in rows)} tokens, "
              f"{sum(r['capped'] for r in rows)} capped, {wall/1000:.1f}s, {peak/2**20:.0f} MiB",
              flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("split", choices=["dev", "test"])
    parser.add_argument("--backend", choices=["mlx", "cuda"],
                        default="mlx" if sys.platform == "darwin" else "cuda")
    parser.add_argument("--server", type=Path, default=SERVER)
    parser.add_argument("--model", type=Path)
    args = parser.parse_args()
    run(args.split, args.model, backend=args.backend, server=args.server)
