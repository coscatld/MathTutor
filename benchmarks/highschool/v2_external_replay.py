"""Compare patched product turns with their original prompts and replies without invoking an LLM.

Do not substitute a cached answer after any prompt change. A mismatch requires a separate model run.
"""
import argparse
import json
import os
from pathlib import Path

if __package__:
    from . import compare
else:
    import compare


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf8").splitlines()]


class Replay(compare.LocalModel):
    async def ask(self, messages, role="teacher"):
        index = len(self.calls)
        self.calls.append(compare.digest(messages))
        expected = self.config["expected"]
        if index >= len(expected) or self.calls[-1] != expected[index]["messages_sha256"]:
            raise ValueError("New prompt or changed call sequence")
        call = expected[index]
        if role == "teacher":
            if self.remaining < call["output_tokens"]:
                raise ValueError("Changed budget")
            self.remaining -= call["output_tokens"]
        # LocalModel.complete passes through the final call's token counts and completion status.
        self.calls[-1] = call
        return call["text"]


def check(turns, expected, qid, timeout, max_tokens):
    replay = Replay(dict(model="Qwen3-4B", timeout=timeout, expected=expected), [])
    keys = []
    try:
        with compare.teacher("M", replay) as send:
            for turn in turns:
                replay.remaining = max_tokens
                reply, status = send(turn["request"])
                keys.append(turn["status"] == status and compare.digest(reply) == turn["response_hash"])
    except Exception as exc:
        return dict(id=qid, error=type(exc).__name__, all_equal=False)
    prompts_equal = replay.calls == expected
    return dict(id=qid, expected_calls=len(expected), prompts_equal=prompts_equal, same_turns=keys,
                all_equal=prompts_equal and all(keys))


def classification(work, split):
    old = read(work/"records"/f"M-{split}.json")
    samples = {q["id"]: q["text"] for q in read(work/"private"/"inputs.json") if q["split"] == split}
    rows = lines(work/"records"/f"M-{split}.jsonl")
    if len(rows) != len(samples) or {r["id"] for r in rows} != set(samples):
        raise ValueError("Missing M observations")
    for row in rows:
        request = samples[row["id"]]
        if compare.digest(request) != row["input_hash"] or (row["calls"] and not row["response"]):
            raise ValueError("Missing or inconsistent input / model response")
        calls = [dict(c, text=row["response"]) for c in row["calls"]]
        yield check([dict(request=request, status=row["status"], response_hash=row["response_hash"])],
                    calls, row["id"], old["timeout_s"], old["output_tokens"])


def correction(work):
    # Students are held fixed here. The check concerns only product prompts and tutor delivery.
    old = read(work/"correction"/"manifest.json")
    trace = lines(work/"private"/"trace.jsonl")
    records = lines(work/"correction"/"records.jsonl")
    for row in records:
        if row["system"] != "M":
            continue
        calls = []
        for call in row["calls"]:
            if call["role"] == "teacher":
                matches = [t for t in trace if all(call[k] == t[k] for k in
                           ("messages_sha256", "input_tokens", "output_tokens", "status"))]
                if len({m["text"] for m in matches}) != 1:
                    raise ValueError("Missing or ambiguous recorded model output")
                calls.append(matches[0])
        turns = [dict(t, response_hash=compare.digest(t["response"])) for t in row["rounds"]]
        if not turns:
            raise ValueError("No delivered turns to compare")
        yield check(turns, calls, row["id"], old["options"]["timeout"], old["options"]["max_tokens"])


if __name__ == "__main__":
    import mathtutor

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("phase", choices=["dev", "holdout", "correction"])
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    os.environ["MATHTUTOR_DISABLE_BANK_LOOKUP"] = "1"
    product = Path(mathtutor.__file__).resolve().parents[2]
    if product/"src" != Path(os.environ["PYTHONPATH"]).resolve():
        raise ValueError("Unexpected product path")
    rows = correction(args.work) if args.phase == "correction" else classification(args.work, args.phase)
    base = read(args.work/"records"/"M-dev.json")["product"]
    results = []
    for record in rows:
        print(record["id"], record["all_equal"], flush=True)
        results.append(record)
    report = dict(phase=args.phase, base=base, candidate=compare.source_hash(product),
                  driver=compare.digest(Path(__file__).read_bytes()), rows=results)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(json.dumps(report, indent=2)+"\n", encoding="utf8")
    if not results or not all(r["all_equal"] for r in results):
        raise SystemExit(1)
