"""Offline Apple Silicon inference. No solutions, family IDs or labels are read."""
from __future__ import annotations

import importlib.metadata
import platform
import time
from pathlib import Path

from mathtutor.application.choice_math import solve_choice
from mathtutor.application.reasoning_contract import (
    FAST_TOKENS, THINK_TOKENS, TEMP, TOP_K, TOP_P, final_choice, prompt_for,
)

REVISION = "3101254bbe4169895668a0e7653c3fd1f313576e"
DEFAULT_MODEL = Path.home()/".cache/huggingface/hub/models--Qwen--Qwen3-4B/snapshots"/REVISION


def extract(text, thinking, capped):
    """A partial answer or an unterminated private channel is not a choice."""
    if capped:
        return ""
    if thinking:
        if text.count("</think>") != 1:
            return ""
        text = text.split("</think>", 1)[1]
    return final_choice(text)


def choose(text, arm, policy):
    if arm in ("fast", "think"):
        return arm, ""
    if arm != "adaptive" or policy is None:
        raise ValueError("Adaptive evaluation needs a frozen policy")
    from mathtutor.application.adaptive_reasoning import route
    decision = route(text, policy, tool_answer=solve_choice(text))
    return decision.mode, decision.answer or ""


class LocalQwen:
    def __init__(self, path, plan):
        import mlx.core as mx
        from mlx_lm import load
        from mlx_lm.sample_utils import make_sampler

        if path.name != REVISION or not (path/"config.json").is_file():
            raise ValueError("Supply the pinned Qwen3-4B snapshot")
        model, self.tok = load(str(path))
        model.set_dtype(mx.float16)
        if plan["weights"] == "int4":
            import mlx.nn as nn
            nn.quantize(model, bits=4, group_size=64)
        elif plan["weights"] != "fp16":
            raise ValueError("Unknown precision")
        mx.eval(model.parameters())
        mx.set_cache_limit(512 * 1024**2)
        self.model, self.plan = model, plan
        self.sampler = make_sampler(temp=TEMP, top_k=TOP_K, top_p=TOP_P)
        self.env = dict(backend="mlx", device=mx.device_info()["device_name"], os=platform.mac_ver()[0],
                        python=platform.python_version(), packages={p:importlib.metadata.version(p)
                        for p in ("mlx","mlx-lm","transformers","tokenizers")})

    def warm(self):
        text = "计算 3+5。\nA. 2\nB. 5\nC. 8\nD. 9\n只输出正确选项的一个大写字母。"
        self.run([dict(id=str(i), text=text) for i in range(4)], "fast", 0, None, warm=True)

    def run(self, questions, arm, seed, policy, *, warm=False):
        import mlx.core as mx
        from mlx_lm.generate import BatchGenerator

        mx.random.seed(seed)
        mx.reset_peak_memory()
        rows, ids, limits, active = [], [], [], []
        start = time.perf_counter_ns()

        def elapsed():
            return (time.perf_counter_ns()-start)/1e6

        # All requests in this wave arrive together. No cross-item history or KV reuse.
        for q in questions:
            mode, answer = choose(q["text"], arm, policy)
            row = dict(id=q["id"], arm=arm, mode=mode)
            rows.append(row)
            if mode == "tool":
                if answer not in ("A", "B", "C", "D"):
                    raise RuntimeError("Tool did not produce a unique option")
                row.update(prediction=answer, input_tokens=0, output_tokens=0,
                           capped=False, latency_ms=elapsed())
                continue
            if mode not in ("think", "fast"):
                raise ValueError("Invalid routing decision")
            messages = [dict(role="user", content=prompt_for(q["text"]))]
            prompt = self.tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True,
                                                   enable_thinking=mode == "think")
            seq = self.tok.encode(prompt, add_special_tokens=False)
            if not 1 <= len(seq) <= 8192:
                raise ValueError("Unexpected input length")
            row["input_tokens"] = len(seq)
            active.append(row)
            ids.append(seq)
            limits.append(8 if warm else THINK_TOKENS if mode == "think" else FAST_TOKENS)
        if active:
            gen = BatchGenerator(self.model, sampler=self.sampler,
                                 stop_tokens=[[t] for t in self.tok.eos_token_ids],
                                 completion_batch_size=self.plan["concurrency"],
                                 prefill_batch_size=self.plan["prefill"], prefill_step_size=256)
            try:
                uids = gen.insert(ids, max_tokens=limits)
                pending = {uid:(row, []) for uid,row in zip(uids, active, strict=True)}
                while events := gen.next_generated():
                    for event in events:
                        row, tokens = pending[event.uid]
                        # Match the V3 tokenizer convention: exclude EOS, count all thinking.
                        if event.finish_reason != "stop":
                            tokens.append(event.token)
                        if event.finish_reason is None:
                            continue
                        if event.finish_reason not in ("length","stop"):
                            raise RuntimeError("Unexpected termination")
                        capped = event.finish_reason == "length"
                        option = extract(self.tok.decode(tokens), row["mode"] == "think", capped)
                        row.update(prediction=option, output_tokens=len(tokens),
                                   capped=capped, latency_ms=elapsed())
                        del pending[event.uid]
                    # Drop finished prompt-cache views before scheduling the next decode.
                    del event, events
                if pending:
                    raise RuntimeError("Missing generation")
            finally:
                gen.close()
        wall = elapsed()
        peak = mx.get_peak_memory()
        mx.clear_cache()
        return rows, wall, peak
