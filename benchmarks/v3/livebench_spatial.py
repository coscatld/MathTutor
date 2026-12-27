"""Ten matched open-response LiveBench v1 spatial items with the upstream judge.

Only local input and prediction files contain third-party data. The scorer
opens gold labels after the inference log has been closed and validated.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import hashlib
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import httpx

from benchmarks.highschool import compare
from benchmarks.highschool.v2_external import MODEL, REVISION
from benchmarks.v3.deeptutor_adapter import DeepTutor, INSTALL, REVISION as DEEPTUTOR_REVISION

DATA = "6fc6498a5dfba553f69f4413feabade1f1a2d384"
JUDGE = "964ac1607a7f0a21505fdb385bba76880cd279ab"
RAW = f"https://raw.githubusercontent.com/LiveBench/LiveBench/{JUDGE}/livebench/judges/v1"
FILES = {
    "livebench.parquet": (
        f"https://huggingface.co/datasets/livebench/reasoning/resolve/{DATA}/data/test-00000-of-00001.parquet",
        "4204bb94c812690ef8ba5f4c1f10b5b1082ca0b7bc532166834f798aa56e2a3c",
    ),
    "livebench/judges/v1/common.py": (
        f"{RAW}/common.py", "96b18b7ea861114a4d962fd078053cc5069839e38b0e26436e0fe37b1871a307",
    ),
    "livebench/judges/v1/reasoning/spatial/utils.py": (
        f"{RAW}/reasoning/spatial/utils.py", "df30af725d4507e5355afd8cc7a2cd4daa63c006efa4ef5a757d2ffddf593ebf",
    ),
}
SYSTEMS = ("qwen", "deep", "v3")
BUDGET, COUNT = 128, 10
SERVER = "http://127.0.0.1:18767/v1/chat/completions"
INPUTS = INSTALL / "spatial_inputs.json"
LOG = INSTALL / "spatial_outputs.jsonl"
MANIFEST = INSTALL / "spatial_manifest.json"
REPORT = INSTALL.parents[2] / "docs/eval/v3/livebench_spatial.json"


def sha(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def verify_files(download=False):
    for name, (url, expected) in FILES.items():
        target = INSTALL / name
        if download and not target.is_file():
            response = httpx.get(url, timeout=60, follow_redirects=True, trust_env=False)
            response.raise_for_status()
            if hashlib.sha256(response.content).hexdigest() != expected:
                raise RuntimeError(f"Unexpected download for {name}")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(response.content)
        if hashlib.sha256(target.read_bytes()).hexdigest() != expected:
            raise RuntimeError(f"Unexpected bytes in {name}")


def sample() -> list[dict]:
    import duckdb

    rows = duckdb.execute(
        "SELECT question_id, turns FROM read_parquet(?) WHERE task = 'spatial'",
        [str(INSTALL / "livebench.parquet")],
    ).fetchall()
    assert len(rows) == len({r[0] for r in rows}) == 50
    assert all(len(turns) == 1 for _, turns in rows)
    return [{"id_sha256": sha(qid), "text": turns[0]}
            for qid, turns in sorted(rows, key=lambda row: sha(row[0]))[:COUNT]]


def prepare():
    verify_files(download=True)
    items = sample()
    INPUTS.write_text(json.dumps(items), encoding="utf-8")
    print(COUNT, "input hash", compare.digest(items))


class Relay(HTTPServer):
    """Enforce one real inference per turn, before the tutor's retry logic."""

    def begin(self):
        self.trace = {"calls": 0, "finish": None}

    def complete(self, body):
        if self.trace["calls"]:
            raise RuntimeError("Second request denied")
        if (body["model"] != MODEL or body["max_tokens"] != BUDGET or body["temperature"] != 0
                or body.get("tools") or body.get("enable_thinking")):
            raise RuntimeError("Unexpected request")
        self.trace.update(calls=1, messages_sha256=compare.digest(body["messages"]))
        response = httpx.post(SERVER, json={**body, "stream": False}, timeout=100, trust_env=False)
        response.raise_for_status()
        result = response.json()
        if (result["model"], result["revision"]) != (MODEL, REVISION):
            raise RuntimeError("Mismatch in pinned model")
        choice = result["choices"][0]
        usage = result["usage"]
        if not 1 <= usage["completion_tokens"] <= BUDGET:
            raise RuntimeError("Invalid token count")
        self.trace.update(finish=choice["finish_reason"], raw_sha256=sha(choice["message"]["content"]),
                          prompt_tokens=usage["prompt_tokens"], output_tokens=usage["completion_tokens"])
        return result


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        try:
            if self.path != "/v1/chat/completions":
                raise ValueError("Unexpected route")
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            result = self.server.complete(body)
        except Exception:
            self.send_error(400)
            return
        self.send_response(200)
        if not body.get("stream"):
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(result).encode())
            return
        # DeepTutor automatically requests continuations on 'length'. Expose
        # only the first output to it. The unmodified reason decides scoring.
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        message = result["choices"][0]["message"]
        for delta, reason in ((message, None), ({}, "stop")):
            chunk = dict(id=result["id"], model=MODEL, created=result["created"],
                         object="chat.completion.chunk",
                         choices=[dict(index=0, delta=delta, finish_reason=reason)])
            if reason:
                chunk["usage"] = result["usage"]
            self.wfile.write(("data: " + json.dumps(chunk) + "\n\n").encode())
        self.wfile.write(b"data: [DONE]\n\n")


@contextlib.contextmanager
def relay():
    with Relay(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server, f"http://127.0.0.1:{server.server_port}/v1"
        finally:
            server.shutdown()
            thread.join()


def run_turn(server, endpoint, deep, arm, item):
    server.begin()
    row = dict(system=arm, id_sha256=item["id_sha256"], input_sha256=sha(item["text"]),
               status="api_error", output="", trace=server.trace)
    try:
        if arm == "deep":
            reply = deep.ask(item["text"])
            row.update(output=reply["text"], system_sha256=reply["system_sha256"])
        else:
            config = dict(model=MODEL, timeout=105, simulate=False, base_url=endpoint, max_tokens=BUDGET)
            model = compare.LocalModel(config, [])
            model.remaining = BUDGET
            if arm == "qwen":
                row["output"] = asyncio.run(model.ask([{"role": "user", "content": item["text"]}]))
            elif arm == "v3":
                with compare.teacher("M", model) as ask:
                    row["output"], row["product_status"] = ask(item["text"])
            else:
                raise ValueError("Unknown system")
        if (row["output"].strip() and row.get("product_status", "COMPLETED") == "COMPLETED"
                and (not server.trace["calls"] or server.trace["finish"] == "stop")):
            row["status"] = None
    except Exception as exc:
        row["exception"] = type(exc).__name__
    if server.trace["finish"] == "length":
        row["status"] = "token_exhaustion"
    return row


def manifest(items):
    root = INSTALL.parents[2]
    files = ("benchmarks/v3/livebench_spatial.py", "benchmarks/highschool/compare.py",
             "benchmarks/v3/serve.py", "benchmarks/v3/deeptutor_adapter.py")
    return dict(data=DATA, judge=JUDGE, model=MODEL, model_revision=REVISION, deep=DEEPTUTOR_REVISION,
                input_sha256=compare.digest(items), sample_rule="sha256(question_id) ascending",
                n=COUNT, max_tokens=BUDGET, max_calls=1, temperature=0, thinking=False,
                code={name: compare.digest((root / name).read_bytes()) for name in files},
                product_sha256=compare.source_hash(root))


def run():
    import mathtutor
    if Path(mathtutor.__file__).resolve().parents[2] != INSTALL.parents[2]:
        raise RuntimeError("Use V3 sources via PYTHONPATH=src")
    os.environ["MATHTUTOR_DISABLE_BANK_LOOKUP"] = "1"
    tempfile.tempdir = str(INSTALL)
    items = json.loads(INPUTS.read_text(encoding="utf-8"))
    assert items == sample()
    with MANIFEST.open("x") as out:
        json.dump(manifest(items), out)
    with relay() as (server, url), DeepTutor(base_url=url, language="en", max_tokens=BUDGET) as deep, \
            LOG.open("x", encoding="utf-8") as log:
        for i, item in enumerate(items):
            for j in range(len(SYSTEMS)):
                arm = SYSTEMS[(i + j) % len(SYSTEMS)]
                row = run_turn(server, url, deep, arm, item)
                print(json.dumps(row), file=log, flush=True)
                print(i + 1, arm, row["trace"]["finish"], row["status"], flush=True)


def aggregate(rows):
    result = {}
    for system in SYSTEMS:
        group = [r for r in rows if r["system"] == system]
        result[system] = dict(n=len(group), correct=sum(r["correct"] for r in group),
                              calls=sum(r["trace"]["calls"] for r in group),
                              **{s: sum(r["status"] == s for r in group)
                                 for s in ("token_exhaustion", "api_error", "eval_error")})
    return result


def score():
    import duckdb

    verify_files()
    items = sample()
    rows = [json.loads(line) for line in LOG.read_text(encoding="utf-8").splitlines()]
    expected = {(q["id_sha256"], arm, sha(q["text"])) for q in items for arm in SYSTEMS}
    if len(rows) != len(expected) or expected != {(r["id_sha256"], r["system"], r["input_sha256"])
                                                  for r in rows}:
        raise RuntimeError("Missing or duplicate matched predictions")
    metadata = json.loads(MANIFEST.read_text())
    if metadata != manifest(items):
        raise RuntimeError("Inputs or code changed during the run")
    sys.path.insert(0, str(INSTALL))
    from livebench.judges.v1 import common
    from livebench.judges.v1.reasoning.spatial import utils
    for module in (common, utils):
        if not Path(module.__file__).resolve().is_relative_to(INSTALL):
            raise RuntimeError("Unexpected LiveBench installation")
    gold = {sha(qid): key for qid, key in duckdb.execute(
        "SELECT question_id,ground_truth FROM read_parquet(?) WHERE task='spatial'",
        [str(INSTALL / "livebench.parquet")]).fetchall()}
    for row in rows:
        answer = row.pop("output")
        row["response_sha256"] = sha(answer)
        question = dict(task="spatial", ground_truth=gold[row["id_sha256"]], turns=[""])
        value, row["status"] = common.score_answer("spatial", question, answer, row["status"])
        row["correct"] = int(value)
    report = dict(manifest=metadata, systems=aggregate(rows), paired=rows)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(report["systems"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "run", "score"))
    {"prepare": prepare, "run": run, "score": score}[parser.parse_args().action]()
