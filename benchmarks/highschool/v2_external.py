"""Single-decision Qwen probe. Never read scoring keys in the worker."""

import argparse
import importlib.metadata
import json
import os
from pathlib import Path
import re
import time

import httpx

if __package__:
    from . import compare
else:
    import compare

MODEL = "Qwen3-4B"
REVISION = "3101254bbe4169895668a0e7653c3fd1f313576e"
HERE = Path(__file__).resolve().parent


class ChoiceModel(compare.LocalModel):
    async def ask(self, messages, role="teacher"):
        if self.remaining <= 0:
            raise RuntimeError("turn_token_cap")
        self.remaining = 0
        row = dict(messages_sha256=compare.digest(messages), status="failed")
        self.calls.append(row)
        now = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=60, trust_env=False) as client:
                response = await client.post("http://127.0.0.1:18767/v1/chat/completions",
                                             json=dict(model=MODEL, messages=messages,
                                                       choices_set=self.config["alphabet"]))
                response.raise_for_status()
            data = response.json()
            choice = data["choices"][0]
            if (data["revision"], data["model"]) != (REVISION, MODEL):
                raise ValueError("Model mismatch")
            value = choice["message"]["content"]
            if len(value) != 1 or value not in self.config["alphabet"]:
                raise ValueError("Invalid classification")
            row.update(input_tokens=data["usage"]["prompt_tokens"], output_tokens=data["usage"]["completion_tokens"],
                       status=choice["finish_reason"])
            return value
        finally:
            row["seconds"] = time.perf_counter() - now


def classify(item, system):
    is_step = item["task"] == "steps"
    alphabet = "0123456789" if is_step else "ABCD"
    model = ChoiceModel(dict(model=MODEL, alphabet=alphabet, timeout=60), [])
    model.remaining = 1
    row = {k: v for k, v in item.items() if k != "text"}
    row.update(system=system, calls=model.calls, response="", input_hash=compare.digest(item["text"]))
    started = time.perf_counter()
    try:
        with compare.teacher(system, model) as send:
            started = time.perf_counter()
            reply, status = send(item["text"])
            row["full_seconds"] = time.perf_counter() - started
            row["status"] = status
            row["response_hash"] = compare.digest(reply)
            if status == "COMPLETED":
                # Never export non-classification text or content copied from source material.
                if len(reply.strip()) == 1 and reply.strip() in alphabet:
                    row["response"] = reply.strip()
                if is_step:
                    match = re.search(r"\d+", reply)
                    row["compat"] = match[0] if match and len(match[0]) <= 9 else ""
    except Exception as exc:
        row.update(status=type(exc).__name__, full_seconds=time.perf_counter()-started)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("system", choices=["B0", "B1", "M"])
    parser.add_argument("split", choices=["dev", "holdout"])
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    tasks = [q for q in json.loads(args.inputs.read_text(encoding="utf-8")) if q["split"] == args.split]
    if args.system != "B1":
        import mathtutor

        product = Path(mathtutor.__file__).resolve().parents[2]
        if product / "src" != Path(os.environ["PYTHONPATH"]).resolve():
            raise ValueError("Product package path mismatch")
    os.environ["MATHTUTOR_DISABLE_BANK_LOOKUP"] = "1"
    ident = f"{args.system}-{args.split}"
    files = ["v2_external.py", "v2_external_data.py", "v2_external_server.py", "compare.py"]
    manifest = dict(primary="M-B1", model=MODEL, revision=REVISION, sampling="forced alphabet argmax",
                    seed=None, output_tokens=1, max_calls=1, retry=0, timeout_s=60,
                    product=compare.source_hash(product) if args.system != "B1" else None,
                    dependencies=compare.digest(sorted((d.name, d.version) for d in importlib.metadata.distributions())),
                    data=compare.digest(tasks), protocol={f: compare.digest((HERE/f).read_bytes()) for f in files},
                    baseline_prompt=compare.digest(compare.PROMPT))
    args.output.mkdir(exist_ok=True, parents=True)
    header = args.output/f"{ident}.json"
    log = args.output/f"{ident}.jsonl"
    if header.exists() and json.loads(header.read_text(encoding="utf-8")) != manifest:
        raise ValueError("Fingerprints differ. Use a new output directory.")
    header.write_text(json.dumps(manifest, indent=2)+"\n", encoding="utf-8")
    done = {json.loads(line)["id"] for line in log.read_text(encoding="utf-8").splitlines()} if log.exists() else set()
    for q in tasks:
        if q["id"] in done:
            continue
        row = classify(q, args.system)
        with log.open("a", encoding="utf-8") as out:
            print(json.dumps(row, ensure_ascii=False), file=out)
        print(ident, q["id"], row["status"], bool(row["response"]), round(row["full_seconds"], 3), flush=True)


if __name__ == "__main__":
    main()
