"""Label-blind workers. Execute from repository root with the desired product on PYTHONPATH."""
import argparse
import contextlib
import json
import os
import time
from pathlib import Path

import httpx

from benchmarks.highschool import compare
from benchmarks.highschool.v2_external import MODEL, REVISION, classify
from benchmarks.v3.deeptutor_adapter import DeepTutor
from benchmarks.v3.freeze import ROOT


def ask(q, arm, agent):
    row = dict(id=q["id"], task=q["task"], group=q["group"], system=arm, input_hash=compare.digest(q["text"]))
    if arm in ("v2", "v3"):
        return classify(q, arm)
    if arm == "solver":
        from mathtutor.application.choice_math import solve_choice
        return dict(**row, response=solve_choice(q["text"]) or "", status="COMPLETED", calls=[])
    started = time.perf_counter()
    try:
        if arm == "deep":
            trace = agent.ask(q["text"])
            answer = trace.pop("text").strip()
            assert trace["calls"] == 1
        else:
            messages = [dict(role="user", content=q["text"])]
            alphabet = "0123456789" if q["task"] == "steps" else "ABCD"
            response = agent.post("http://127.0.0.1:18767/v1/chat/completions",
                                  json=dict(model=MODEL, messages=messages, choices_set=alphabet))
            response.raise_for_status()
            obj = response.json()
            assert obj["revision"] == REVISION and obj["model"] == MODEL
            answer = obj["choices"][0]["message"]["content"]
            trace = dict(messages_sha256=compare.digest(messages), **obj["usage"])
        row.update(response=answer if len(answer) == 1 else "", status="COMPLETED", calls=[trace])
    except Exception as exc:
        row.update(response="", status=type(exc).__name__, calls=[])
        print(row["id"], type(exc).__name__, flush=True)
    row["full_seconds"] = time.perf_counter() - started
    return row


def run(name, arm):
    os.environ["MATHTUTOR_DISABLE_BANK_LOOKUP"] = "1"
    tasks = json.loads((ROOT / f"{name}.json").read_text(encoding="utf8"))
    if arm == "deep":
        tasks = [q for q in tasks if q["task"] != "steps"]
    assert all(set(q) == {"id", "task", "group", "text"} for q in tasks)
    manifest = dict(model=MODEL, revision=REVISION, tasks=compare.digest(tasks), system=arm, budget=1,
                    code={f: compare.digest(Path(f).read_bytes()) for f in
                          ["benchmarks/v3/run.py", "benchmarks/v3/serve.py", "benchmarks/v3/deeptutor_adapter.py",
                           "benchmarks/highschool/compare.py", "benchmarks/highschool/v2_external.py"]})
    if arm in ("v2", "v3", "solver"):
        import mathtutor
        path = Path(mathtutor.__file__).resolve().parents[2]
        assert path == ((ROOT / "v2").resolve() if arm == "v2" else Path.cwd())
        manifest["product"] = compare.source_hash(path)
    log = ROOT / f"{name}-{arm}.jsonl"
    meta = log.with_suffix(".manifest")
    if meta.exists() and json.loads(meta.read_text()) != manifest:
        raise ValueError("Input, model, or code changed. Start a separate run.")
    meta.write_text(json.dumps(manifest, indent=2) + "\n")
    done = {json.loads(line)["id"] for line in log.read_text().splitlines()} if log.exists() else set()
    conn = DeepTutor() if arm == "deep" else (
        httpx.Client(timeout=60, trust_env=False) if arm == "qwen" else contextlib.nullcontext())
    with conn as agent, log.open("a", encoding="utf8") as stream:
        for i, q in enumerate(tasks):
            if q["id"] in done:
                continue
            row = ask(q, arm, agent)
            print(json.dumps(row), file=stream, flush=True)
            if not i % 25:
                print(i, row["status"], round(row.get("full_seconds", 0), 2), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("cohort")
    p.add_argument("arm", choices=("qwen", "v2", "v3", "deep", "solver"))
    args = p.parse_args()
    run(args.cohort, args.arm)
