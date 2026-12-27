"""Single-machine Qwen3 adapter for the external, forced-choice probe.

One pass over a prompt, no sampling or labels. Used only on loopback.
"""
import argparse
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer
import uvicorn


def serve(directory: Path, port: int):
    app = FastAPI()
    tokenizer = AutoTokenizer.from_pretrained(directory, local_files_only=True, trust_remote_code=False)
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    dtype = torch.float16 if device == "mps" else torch.float32
    model = AutoModelForCausalLM.from_pretrained(directory, local_files_only=True, trust_remote_code=False,
                                                 dtype=dtype).to(device).eval()
    vocabulary = {symbol: tokenizer.encode(symbol, add_special_tokens=False) for symbol in "ABCD0123456789"}
    assert all(len(ids) == 1 for ids in vocabulary.values())

    @torch.inference_mode()
    def predict(messages, choices):
        text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True,
                                             enable_thinking=False)
        inputs = tokenizer(text, return_tensors="pt", add_special_tokens=False).to(device)
        size = inputs.input_ids.shape[1]
        if size > 8192:
            raise HTTPException(400, "Context budget exceeded")
        logits = model(**inputs, logits_to_keep=1, use_cache=False).logits[0, -1]
        ids = [vocabulary[c][0] for c in choices]
        return choices[int(logits[ids].argmax())], size

    @app.post("/v1/chat/completions")
    async def run(body: dict):
        chars = body["choices_set"]
        if body["model"] != "Qwen3-4B" or chars not in ("ABCD", "0123456789"):
            raise HTTPException(400, "Unsupported probe")
        start = time.monotonic()
        value, n = predict(body["messages"], chars)
        print(time.strftime("%H:%M:%S"), n, round(time.monotonic() - start, 3), flush=True)
        return dict(model="Qwen3-4B", revision=directory.name, usage=dict(prompt_tokens=n, completion_tokens=1),
                    choices=[dict(message=dict(role="assistant", content=value), finish_reason="stop")])

    uvicorn.run(app, host="127.0.0.1", port=port, access_log=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--port", type=int, default=18767)
    args = parser.parse_args()
    serve(args.directory, args.port)
