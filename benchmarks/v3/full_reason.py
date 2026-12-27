"""Expand the 96-question Qwen short-answer trial to every held-out item.

Never read keys during generation. Reuse the 96 completed trials exactly once,
with the same prompt and budget, before running the remaining 1,056 requests.
"""
import argparse
import json
from pathlib import Path

from benchmarks.highschool.compare import digest
from benchmarks.highschool.v2_external import MODEL, REVISION
from benchmarks.v3.reason import BUDGET, DIRECT, REQUEST, payload
from benchmarks.v3.score import ROOT, load, read

BATCH = 48


def messages(task):
    assert task["text"].endswith(DIRECT)
    return [{"role": "user", "content": task["text"].removesuffix(DIRECT) + REQUEST}]


def prepare():
    tasks = load("bank.json")
    by_id = {q["id"]: q for q in tasks}
    paired, prompts = payload()
    initial = read("reason-qwen", [q["id"] for q in paired])
    assert len(by_id) == len(tasks) == 1152
    for task, prompt in zip(paired, prompts, strict=True):
        assert by_id[task["id"]] == task
        assert messages(task)[0]["content"] == prompt
        assert initial[task["id"]]["message_sha"] == digest(messages(task))
    more = [q for q in tasks if q["id"] not in initial]
    assert len(more) == 1056
    return tasks, initial, more


def generate(path):
    import mlx.core as mx
    from mlx_lm import load as load_weights
    from mlx_lm.generate import batch_generate

    assert path.name == REVISION
    tasks, initial, more = prepare()
    meta = dict(model=MODEL, revision=REVISION, thinking=False, max_tokens=BUDGET, sampling="greedy",
                data=digest(tasks), messages=digest([messages(q) for q in tasks]),
                initial=digest(initial), initial_batch=16, additional_batch=BATCH, reused=len(initial),
                additional=len(more), primary="explicit final answer", secondary="separate line",
                code=digest(Path(__file__).read_bytes()))
    manifest = ROOT / "full-reason.manifest"
    log = ROOT / "more-qwen.jsonl"
    if log.exists() or manifest.exists():
        assert meta == load(manifest.name)
    manifest.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf8")
    done = [json.loads(r) for r in log.read_text(encoding="utf8").splitlines()] if log.exists() else []
    assert [r["id"] for r in done] == [q["id"] for q in more[:len(done)]]
    model, tok = load_weights(str(path))
    model.set_dtype(mx.float16)
    mx.eval(model.parameters())
    mx.set_cache_limit(1024**3)
    with log.open("a", encoding="utf8") as stream:
        for i in range(len(done), len(more), BATCH):
            chunk = more[i:i+BATCH]
            batch_messages = [messages(q) for q in chunk]
            ids = [tok.encode(tok.apply_chat_template(m, tokenize=False, enable_thinking=False,
                              add_generation_prompt=True), add_special_tokens=False) for m in batch_messages]
            assert max(map(len, ids)) <= 8192
            outputs = batch_generate(model, tok, ids, max_tokens=BUDGET, return_token_ids=True,
                                     prefill_batch_size=4, completion_batch_size=BATCH, prefill_step_size=256)
            for q, m, seq, raw, tokens in zip(chunk, batch_messages, ids, outputs.texts, outputs.token_ids,
                                             strict=True):
                row = dict(id=q["id"], raw=raw, input_tokens=len(seq), tokens=len(tokens),
                           message_sha=digest(m), capped=len(tokens) >= BUDGET)
                print(json.dumps(row, ensure_ascii=False), file=stream, flush=True)
            print(i + len(chunk), len(more), flush=True)
            del outputs
            mx.clear_cache()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    generate(parser.parse_args().directory)
