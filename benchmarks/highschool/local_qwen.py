"""Optional loopback-only Qwen text adapter for small, zero-fee development runs."""
import argparse
import asyncio
import json
import time
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer
import uvicorn


def load(path):
    tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True, trust_remote_code=False)
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    model = AutoModelForCausalLM.from_pretrained(path, local_files_only=True, trust_remote_code=False,
                                                dtype=torch.float16 if device == "mps" else torch.float32)
    model.to(device).eval()

    @torch.inference_mode()
    def generate(messages, limit, prefill, numeric):
        text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True, enable_thinking=False)
        extra = {}
        if prefill or numeric:
            text += "我的答案（只写一个数）："
            if not numeric:
                extra = dict(stop_strings=["\n"], tokenizer=tokenizer)
        batch = tokenizer(text, add_special_tokens=False, return_tensors="pt").to(device)
        n = batch.input_ids.shape[1]
        if n > 8192:
            raise HTTPException(400, "Prompt exceeds development limit")
        if numeric:
            # Same syntax-only constraint for retries and the fresh hint-only
            # probe. No expected answer, range or answer length is supplied.
            symbols = {c: tokenizer.encode(c, add_special_tokens=False) for c in "0123456789-./"}
            if any(len(ids) != 1 for ids in symbols.values()):
                raise HTTPException(400, "Expected single-token digits")
            ids = {c: tokens[0] for c, tokens in symbols.items()}
            digits = [ids[c] for c in "0123456789"]

            def allowed(_batch_id, tokens):
                suffix = tokens[n:].tolist()
                if not suffix:
                    return digits + [ids["-"]]
                if suffix[-1] not in digits:
                    return digits
                choices = digits + [tokenizer.eos_token_id]
                if ids["/"] not in suffix and ids["."] not in suffix:
                    choices.extend([ids["."], ids["/"]])
                return choices

            extra = dict(prefix_allowed_tokens_fn=allowed)
        result = model.generate(**batch, do_sample=False, max_new_tokens=limit, **extra)
        completion = result[0, n:]
        return (tokenizer.decode(completion, skip_special_tokens=True).strip(), n, len(completion),
                "length" if len(completion) == limit else "stop")
    return generate


def serve(path, port):
    app = FastAPI()
    worker = load(path)
    lock = asyncio.Lock()

    @app.post("/v1/chat/completions")
    async def chat(body: dict):
        messages = body["messages"]
        if body.get("model") != "Qwen3-4B" or any(not isinstance(m.get("content"), str) for m in messages):
            raise HTTPException(400, "Qwen3-4B text only")
        limit = min(512, int(body.get("max_tokens") or 512))
        async with lock:
            text, n, k, reason = await asyncio.to_thread(worker, messages, limit, body.get("student_prefill") is True,
                                                     body.get("student_numeric") is True)
        meta = dict(id=f"local-{uuid4().hex}", model="Qwen3-4B", created=int(time.time()))
        usage = dict(prompt_tokens=n, completion_tokens=k, total_tokens=n+k)
        if body.get("stream"):
            # Buffer model output once. This adapter cannot measure time to first token.
            def chunks():
                for data, end in [({"role":"assistant","content":text},None), ({},reason)]:
                    obj = dict(**meta, object="chat.completion.chunk", choices=[dict(index=0,delta=data,finish_reason=end)])
                    if end:
                        obj["usage"] = usage
                    yield "data: "+json.dumps(obj,ensure_ascii=False)+"\n\n"
                yield "data: [DONE]\n\n"
            return StreamingResponse(chunks(),media_type="text/event-stream")
        return dict(**meta, object="chat.completion", usage=usage,
                    choices=[dict(index=0,message=dict(role="assistant",content=text),finish_reason=reason)])
    uvicorn.run(app, host="127.0.0.1", port=port, access_log=False)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("directory")
    p.add_argument("--port", type=int, default=18765)
    args = p.parse_args()
    serve(args.directory, args.port)
