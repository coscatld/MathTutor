"""Re-enter the actual V3 WS with frozen Qwen decisions for identical inputs only.

This reuses *predictions*, never labels. No offline result is presented as a
new inference. Each item gets a separate client and SQLite database.
"""
import argparse
import json
import os
from pathlib import Path
import time

from benchmarks.highschool import compare
from benchmarks.highschool.v2_external import ChoiceModel, MODEL
from benchmarks.v3.freeze import ROOT


def run_one(item, source):
    class Replay(ChoiceModel):
        async def ask(self, messages, role="teacher"):
            if self.calls or source["status"] != "COMPLETED":
                raise RuntimeError("Invalid replay")
            call, = source["calls"]
            if compare.digest(messages) != call["messages_sha256"]:
                raise ValueError("Refusing to replay a different prompt")
            self.calls.append(dict(call, replay=True, status="stop", output_tokens=call["completion_tokens"],
                                   input_tokens=call["prompt_tokens"]))
            return source["response"]

    model = Replay(dict(model=MODEL, timeout=60), [])
    row = {k: item[k] for k in ("id", "task", "group")}
    row.update(system="v3", input_hash=compare.digest(item["text"]), calls=model.calls, response="")
    if source["id"] != item["id"] or row["input_hash"] != source["input_hash"]:
        raise ValueError("Wrong paired record")
    with compare.teacher("v3", model) as send:
        reply, status = send(item["text"])
    row["status"] = status
    row["response_hash"] = compare.digest(reply)
    if status == "COMPLETED" and reply.strip() in list("ABCD"):
        row["response"] = reply.strip()
    return row


def read(path):
    return [json.loads(line) for line in path.read_text(encoding="utf8").splitlines()] if path.exists() else []


def main(name, follow):
    os.environ["MATHTUTOR_DISABLE_BANK_LOOKUP"] = "1"
    from mathtutor import __file__ as product

    tasks = json.loads((ROOT/f"{name}.json").read_text(encoding="utf8"))
    items = {q["id"]: q for q in tasks if q["task"] != "steps"}
    log = ROOT/f"{name}-replay.jsonl"
    meta = log.with_suffix(".manifest")
    product_hash = compare.source_hash(Path(product).resolve().parents[2])
    manifest = dict(product=product_hash, code=compare.digest(Path(__file__).read_bytes()),
                    source=compare.digest(tasks), system="v3", reuse="matching user messages only")
    if meta.exists() and json.loads(meta.read_text()) != manifest:
        raise ValueError("Replay inputs changed")
    meta.write_text(json.dumps(manifest, indent=2)+"\n")
    done = {r["id"] for r in read(log)}
    with log.open("a", encoding="utf8") as f:
        while done != set(items):
            baseline = ROOT/f"{name}-qwen.jsonl"
            if baseline.exists():
                if json.loads(baseline.with_suffix(".manifest").read_text())["tasks"] != manifest["source"]:
                    raise ValueError("Baseline source mismatch")
                for line in baseline.read_bytes().splitlines(keepends=True):
                    if not line.endswith(b"\n"):
                        break
                    source = json.loads(line)
                    key = source["id"]
                    if key in done or key not in items:
                        continue
                    row = run_one(items[key], source)
                    print(json.dumps(row), file=f, flush=True)
                    done.add(key)
                    if len(done) % 50 == 0:
                        print(len(done), flush=True)
            if not follow and done != set(items):
                raise ValueError("Incomplete baseline")
            if done != set(items):
                time.sleep(2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("cohort", choices=["external", "bank"])
    parser.add_argument("--follow", action="store_true")
    args = parser.parse_args()
    main(args.cohort, args.follow)
