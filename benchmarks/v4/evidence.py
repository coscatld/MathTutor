"""Assemble complete ledgers, freeze development results, and audit them offline."""
import argparse
import json
import tempfile
from pathlib import Path

from benchmarks.v4.data import (
    PLAN, POLICY, PUBLIC, WORK, blinded, canonical, corpus, dev_pairs, digest, lines, read_lines,
)
from benchmarks.v4.run import (
    BASE_SOURCES, ROUTER, atomic, jobs, load_plan, source_files, normalized_hash, validate_wave, verify_inputs,
)
from benchmarks.v4.runtime import choose


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(Path(path).read_text(encoding="utf8"))


def check_manifest(meta, split, questions):
    require(meta["split"] == split, "Wrong split")
    require(meta["sources"] == {p:normalized_hash(p) for p in source_files(split)},
            "Inference source fingerprint mismatch")
    require(meta["input_sha256"] == digest(lines(questions)), "Input fingerprint mismatch")
    env = meta["environment"]
    plan = load_plan(env["backend"])
    if env["backend"] == "cuda":
        require(env["build"] == plan["cuda"]["build"] and env["gpu_layers"] == 37 and
                env["weights_sha256"] == plan["cuda"]["sha256"] and
                env["slots"] == plan["concurrency"], "Unrecognized CUDA environment")
    if split == "test":
        require(env == read(PUBLIC/"dev_manifest.json")["environment"], "Mixed inference environments")
    verify_inputs(split, questions, plan)


def check_routes(records, cohort, policy):
    questions = {r["id"]: r for r in cohort}
    for row in records:
        q = questions[row["id"]]
        require((row["group"], row["domain"]) == (q["family"], q["domain"]), "Crossed question")
        if row["arm"] == "adaptive":
            mode, answer = choose(blinded(q)["text"], "adaptive", policy)
            require(row["mode"] == mode, "Adaptive route differs from frozen model")
            if mode == "tool":
                require(answer == row["prediction"], "Exact tool mismatch")


def archive(split):
    """Grade nothing here. Join only domain and family after every run has finished."""
    cohort = corpus(split)
    questions = list(map(blinded,cohort))
    folder = WORK/split
    meta = read(folder/"manifest.json")
    check_manifest(meta, split, questions)
    plan = load_plan(meta["environment"]["backend"])
    expected, records, peaks = {"manifest.json"}, [], []
    for b, arm, part, seed in jobs(split, len(cohort), plan):
        batch = f"{split}-{b:03d}"
        name = f"{batch}-{arm}.json"
        expected.add(name)
        run = read(folder/name)
        require(run["manifest"] == digest(canonical(meta)) and run["seed"] == seed, "Unexpected trial")
        validate_wave(run["rows"], questions[part], arm)
        peaks.append(run["peak"])
        for q,r in zip(cohort[part], run["rows"], strict=True):
            require(r["batch"] == batch, "Wave mismatch")
            records.append(dict(r, group=q["family"], domain=q["domain"]))
    require(expected == {p.name for p in folder.glob("*.json")}, "Unexpected checkpoint files")
    check_routes(records, cohort, read(POLICY) if split == "test" else None)
    PUBLIC.mkdir(parents=True, exist_ok=True)
    ledger = lines(records)
    (PUBLIC/f"{split}_predictions.jsonl").write_bytes(ledger)
    summary = dict(**meta, waves=len(peaks), peak_memory_bytes=max(peaks),
                   n_predictions=len(records), ledger_sha256=digest(ledger))
    atomic(PUBLIC/f"{split}_manifest.json", summary)
    print(split, len(records), digest(ledger))


def calibrate_check():
    from benchmarks.v4.calibrate import main
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder)/"pairs.jsonl"
        file.write_bytes(lines(dev_pairs(read_lines(PUBLIC/"dev_predictions.jsonl"))))
        main([str(file), "--check"])


def freeze_record():
    calibration = read(PUBLIC/"calibration.json")
    policy = read(POLICY)
    require(calibration["status"] == "frozen" and policy == calibration["policy"],
            "No validated calibration")
    names = [*BASE_SOURCES, "benchmarks/v4/evidence.py", ROUTER, PLAN.as_posix(), POLICY.as_posix(), "benchmarks/v4/calibrate.py",
             *((PUBLIC/file).as_posix() for file in ("calibration.json", "calibration_oof.jsonl",
                                             "dev_predictions.jsonl", "dev_manifest.json"))]
    return dict(files={p:normalized_hash(p) for p in names}, threshold=policy["threshold"],
                test_blinded_sha256=digest(lines(blinded(q) for q in corpus("test"))))


def check_ledger(split):
    cohort = corpus(split)
    questions = list(map(blinded,cohort))
    records = read_lines(PUBLIC/f"{split}_predictions.jsonl")
    meta = read(PUBLIC/f"{split}_manifest.json")
    check_manifest(meta, split, questions)
    require(digest(lines(records)) == meta["ledger_sha256"], "Modified trial records")
    offset = 0
    plan = load_plan(meta["environment"]["backend"])
    schedule = list(jobs(split, len(questions), plan))
    for b,arm,part,_ in schedule:
        size = part.stop-part.start
        block = records[offset:offset+size]
        validate_wave(block, questions[part], arm)
        require({r["batch"] for r in block} == {f"{split}-{b:03d}"} and
                len({r["batch_ms"] for r in block}) == 1, "Wrong batch identity or duration")
        offset += size
    require(len(records)==offset==meta["n_predictions"] and len(schedule)==meta["waves"],
            "Incomplete or duplicated run")
    check_routes(records, cohort, read(POLICY) if split=="test" else None)


def freeze():
    check_ledger("dev")
    calibrate_check()
    snapshot = freeze_record()
    path = PUBLIC/"freeze.json"
    if path.exists():
        require(read(path) == snapshot, "A different policy was already frozen")
    elif (WORK/"test").exists() or (PUBLIC/"test_predictions.jsonl").exists():
        raise ValueError("Existing test results must not be used for calibration")
    else:
        atomic(path, snapshot)
    print("Threshold",snapshot["threshold"], normalized_hash(path))


def verify():
    check_ledger("dev")
    calibrate_check()
    require(freeze_record() == read(PUBLIC/"freeze.json"), "Calibration has changed")
    check_ledger("test")
    from benchmarks.v4.report import score
    require(score(read_lines(PUBLIC/"test_predictions.jsonl")) == read(PUBLIC/"test_scores.json"),
            "Recomputed metrics differ")
    print("All blinded inputs, routing decisions, token limits, paired counts and metrics verified.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=("dev", "test", "freeze", "verify"))
    args = parser.parse_args()
    if args.stage in ("dev", "test"):
        archive(args.stage)
    else:
        {"freeze":freeze, "verify":verify}[args.stage]()
