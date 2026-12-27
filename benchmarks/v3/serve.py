"""Local MLX inference. The same Qwen3-4B weights serve all arms. No gold input."""
import argparse
import json
import time
from pathlib import Path

import mlx.core as mx
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from mlx_lm import load
from mlx_lm.models.cache import make_prompt_cache, trim_prompt_cache

MODEL = "Qwen3-4B"
REVISION = "3101254bbe4169895668a0e7653c3fd1f313576e"


def serve(path, port):
    if path.name != REVISION:
        raise ValueError("Use the pinned, locally downloaded snapshot")
    model, tok = load(str(path))
    print(model.model.embed_tokens.weight.dtype, flush=True)
    model.set_dtype(mx.float16)
    mx.eval(model.parameters())
    mx.set_cache_limit(1024**3)
    single = {c: tok.encode(c, add_special_tokens=False) for c in "ABCD0123456789-./"}
    assert all(len(x) == 1 for x in single.values())
    vocab = {c: ids[0] for c, ids in single.items()}
    app = FastAPI()
    last, cache = [], make_prompt_cache(model)

    def predict(body):
        nonlocal last, cache
        limit = int(body.get("max_tokens", 1))
        numeric = body.get("student_numeric", False)
        alphabet = body.get("choices_set", "ABCD" if limit == 1 else None)
        if body.get("model") != MODEL or alphabet not in (None, "ABCD", "0123456789") or not 1 <= limit <= 512:
            raise HTTPException(400, "Invalid budget or model")
        prompt = tok.apply_chat_template(body["messages"], tokenize=False, add_generation_prompt=True,
                                         enable_thinking=False)
        if numeric:
            prompt += "我的答案（只写一个数）："
        ids = tok.encode(prompt, add_special_tokens=False)
        n = len(ids)
        if not 0 < n <= 8192:
            raise HTTPException(400, "Context budget exceeded")
        # Reuse only an identical long token prefix. Never attend to another question.
        shared = 0
        for x, y in zip(ids[:-1], last):
            if x != y:
                break
            shared += 1
        if shared >= 256 and alphabet and last:
            trim_prompt_cache(cache, len(last) - shared)
            assert cache[0].offset == shared
        else:
            cache, shared = make_prompt_cache(model), 0
        last = []
        seq = ids[shared:]
        out = []
        digits = [vocab[c] for c in "0123456789"]
        for step in range(limit):
            hidden = model.model(mx.array([seq]), cache=cache)[:, -1:, :]
            head = getattr(model, "lm_head", model.model.embed_tokens.as_linear)
            logits = head(hidden)[0, 0]
            if alphabet:
                idx = mx.argmax(logits[mx.array([vocab[c] for c in alphabet])]).item()
                last = ids
                return alphabet[idx], n, 1, "stop", shared
            if numeric:
                allowed = digits.copy()
                if not out:
                    allowed.append(vocab["-"])
                elif out[-1] in digits:
                    allowed.append(tok.eos_token_id)
                    if not {vocab["."], vocab["/"]}.intersection(out):
                        allowed += [vocab["."], vocab["/"]]
                token = allowed[mx.argmax(logits[mx.array(allowed)]).item()]
            else:
                token = mx.argmax(logits).item()
            if token in tok.eos_token_ids:
                return tok.decode(out).strip(), n, step + 1, "stop", shared
            seq = [token]
            out.append(token)
        return tok.decode(out).strip(), n, limit, "length", shared

    @app.post("/v1/chat/completions")
    async def run(body: dict):
        start = time.monotonic()
        text, n, k, reason, shared = predict(body)
        print(n, k, shared, round(time.monotonic() - start, 3), flush=True)
        meta = dict(id=f"local-{time.time_ns()}", model=MODEL, revision=REVISION, created=int(time.time()))
        usage = dict(prompt_tokens=n, completion_tokens=k, total_tokens=n+k)
        message = dict(role="assistant", content=text)
        if body.get("stream"):
            def chunks():
                for data, end in [(message, None), ({}, reason)]:
                    obj = dict(**meta, object="chat.completion.chunk",
                               choices=[dict(index=0, delta=data, finish_reason=end)])
                    if end:
                        obj["usage"] = usage
                    yield "data: " + json.dumps(obj) + "\n\n"
                yield "data: [DONE]\n\n"
            return StreamingResponse(chunks(), media_type="text/event-stream")
        return dict(**meta, object="chat.completion", usage=usage,
                    choices=[dict(index=0, message=message, finish_reason=reason)])

    uvicorn.run(app, host="127.0.0.1", port=port, access_log=False)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("directory", type=Path)
    p.add_argument("--port", type=int, default=18767)
    args = p.parse_args()
    serve(args.directory, args.port)
