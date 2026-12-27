"""Pinned local llama.cpp CUDA worker. Only option letters and measurements leave run()."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import http.client
import importlib.metadata
import json
import math
import os
from pathlib import Path
import platform
import socket
import subprocess
import threading
import time

from benchmarks.v4.data import WORK
from benchmarks.v4.runtime import choose, extract
from mathtutor.application.reasoning_contract import (
    FAST_TOKENS, THINK_TOKENS, TEMP, TOP_K, TOP_P, prompt_for,
)

SERVER = WORK / "llama" / ("llama-server.exe" if os.name == "nt" else "llama-server")
REVISION = "bc640142c66e1fdd12af0bd68f40445458f3869b"
ARMS = ("fast", "think", "adaptive")


def file_hash(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def template(user, thinking):
    # Verified against /apply-template with enable_thinking both on and off at startup.
    prefix = f"<|im_start|>user\n{user}<|im_end|>\n<|im_start|>assistant\n"
    return prefix if thinking else prefix + "<think>\n\n</think>\n\n"


def trial_seed(seed, arm, slot):
    return seed + ARMS.index(arm) * 100_000 + slot * 1000


def decode(result, params, thinking):
    settings = result["generation_settings"]
    if (result["id_slot"] != params["id_slot"] or
            settings["samplers"] != params["samplers"] or
            any(not math.isclose(settings[k], params[k], abs_tol=1e-6)
                for k in ("temperature", "top_p", "top_k", "min_p", "seed", "n_predict"))):
        raise RuntimeError("Server sampling settings changed")
    stop = result["stop_type"]
    ids = result["tokens"]
    if (stop not in ("eos", "limit") or not result["stop"] or result["truncated"] or
            len(ids) != result["tokens_predicted"] or not 0 < len(ids) <= params["n_predict"]):
        raise RuntimeError("Invalid completion or context overflow")
    capped = stop == "limit"
    if not capped and ids[-1] not in {128247, 151643, 151645, 151662, 151663, 151664}:
        raise RuntimeError("Unexpected Qwen3 stop token")
    if capped and len(ids) != params["n_predict"]:
        raise RuntimeError("Early length limit")
    # The native endpoint returns the sampled EOG ID as part of the sequence.
    return dict(prediction=extract(result["content"], thinking, capped), capped=capped,
                input_tokens=result["tokens_evaluated"], output_tokens=len(ids) - int(not capped))


class CudaQwen:
    def __init__(self, port, plan, memory):
        self.port = port
        self.plan = plan
        self.memory = memory

    def request(self, path, payload=None, timeout=900):
        # Explicit loopback TCP: never consult a proxy, follow a redirect, or log a response.
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)
        try:
            body = json.dumps(payload).encode() if payload is not None else None
            conn.request("POST" if body else "GET", path, body, {"Content-Type": "application/json"})
            response = conn.getresponse()
            if response.status != 200:
                raise RuntimeError(f"Local llama-server returned HTTP {response.status}")
            return json.loads(response.read())
        finally:
            conn.close()

    def warm(self):
        text = "计算 3+5。\nA. 2\nB. 5\nC. 8\nD. 9\n只输出正确选项的一个大写字母。"
        for thinking in (False, True):
            user = prompt_for(text)
            data = {"messages": [{"role": "user", "content": user}],
                    "chat_template_kwargs": {"enable_thinking": thinking}}
            if self.request("/apply-template", data)["prompt"] != template(user, thinking):
                raise RuntimeError("Qwen chat template mismatch")
        self.run([dict(id=str(i), text=text) for i in range(self.plan["concurrency"])],
                 "fast", 0, None, warm=True)

    def run(self, questions, arm, seed, policy, *, warm=False):
        slots = self.plan["concurrency"]
        if not 0 < len(questions) <= slots:
            raise ValueError("Wave exceeds available slots")
        peak = [self.memory()]
        done = threading.Event()

        def sample():
            while not done.wait(.1):
                peak[0] = max(peak[0], self.memory())

        def elapsed():
            return (time.perf_counter_ns() - start) / 1e6

        def complete(row, text, slot):
            thinking = row["mode"] == "think"
            params = dict(prompt=template(prompt_for(text), thinking), return_tokens=True,
                          temperature=TEMP, top_k=TOP_K, top_p=TOP_P, min_p=0.0,
                          samplers=self.plan["cuda"]["samplers"], cache_prompt=False,
                          seed=trial_seed(seed, arm, slot), id_slot=slot,
                          n_predict=8 if warm else THINK_TOKENS if thinking else FAST_TOKENS)
            answer = decode(self.request("/completion", params), params, thinking)
            row.update(answer, latency_ms=elapsed())

        rows, requests = [], []
        with ThreadPoolExecutor(max_workers=slots + 1) as pool:
            monitor = pool.submit(sample)
            start = time.perf_counter_ns()
            try:
                for i, q in enumerate(questions):
                    mode, answer = choose(q["text"], arm, policy)
                    row = dict(id=q["id"], arm=arm, mode=mode)
                    rows.append(row)
                    if mode == "tool":
                        row.update(prediction=answer, input_tokens=0, output_tokens=0,
                                   capped=False, latency_ms=elapsed())
                    elif mode in ("fast", "think"):
                        requests.append((row, q["text"], i))
                    else:
                        raise ValueError("Unknown route")
                futures = [pool.submit(complete, *request) for request in requests]
                for result in futures:
                    result.result()
                wall = elapsed()
            finally:
                done.set()
                monitor.result()
        return rows, wall, max(peak[0], self.memory())


@contextmanager
def cuda_engine(plan, model=None, server=SERVER):
    import pynvml as nv

    cfg, slots = plan["cuda"], plan["concurrency"]
    model = model or WORK / "local" / cfg["file"]
    if (plan["backend"] != "cuda" or plan["revision"] != REVISION or
            plan["weights"] != "Q4_K_M" or file_hash(model) != cfg["sha256"]):
        raise ValueError("Expected the pinned Qwen3-4B Q4_K_M GGUF")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    args = [str(server), "-m", str(model), "--offline", "--no-webui", "--no-slots",
            "--host", "127.0.0.1", "--port", str(port), "-np", str(slots),
            "--threads-http", str(slots + 4), "-c", str(slots * cfg["context_per_slot"]),
            "--no-kv-unified", "-ngl", "all", "--device", "CUDA0", "--fit", "off",
            "-fa", "on", "-ctk", cfg["kv"], "-ctv", cfg["kv"], "-b", "1024", "-ub", "512",
            "--cache-ram", "0", "--no-cache-prompt", "--no-context-shift",
            "--log-colors", "off", "--log-verbosity", "4"]
    # Read only startup markers. Neither prompts nor generated content go to disk.
    offloaded, cuda = threading.Event(), threading.Event()

    def drain(stream):
        for line in stream:
            if b"offloaded 37/37 layers to GPU" in line:
                offloaded.set()
            if b"CUDA0 model buffer size" in line:
                cuda.set()

    nv.nvmlInit()
    try:
        handle = nv.nvmlDeviceGetHandleByIndex(0)
        engine = CudaQwen(port, plan, lambda: nv.nvmlDeviceGetMemoryInfo(handle).used)
        env = {k: v for k, v in os.environ.items() if not k.startswith("LLAMA_")}
        env["CUDA_VISIBLE_DEVICES"] = "0"
        with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              stdin=subprocess.DEVNULL, env=env,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as proc:
            reader = threading.Thread(target=drain, args=(proc.stdout,), daemon=True)
            reader.start()
            try:
                deadline = time.monotonic() + 120
                while time.monotonic() < deadline:
                    if proc.poll() is not None:
                        raise RuntimeError(f"llama-server exited during startup ({proc.returncode})")
                    try:
                        if engine.request("/health", timeout=2)["status"] == "ok":
                            break
                    except (OSError, RuntimeError):
                        pass
                    time.sleep(.25)
                else:
                    raise TimeoutError("llama-server failed to start")
                props = engine.request("/props")
                if not (offloaded.wait(2) and cuda.wait(2) and proc.poll() is None and
                        props["build_info"] == cfg["build"] and props["total_slots"] == slots and
                        props["default_generation_settings"]["n_ctx"] == cfg["context_per_slot"] and
                        props["model_ftype"] == "Q4_K - Medium" and Path(props["model_path"]).samefile(model)):
                    raise RuntimeError("Required CUDA offload, build or model configuration missing")
                engine.env = dict(
                    backend="cuda", build=cfg["build"], server_sha256=file_hash(server),
                    weights_sha256=cfg["sha256"], device=nv.nvmlDeviceGetName(handle),
                    driver=nv.nvmlSystemGetDriverVersion(), gpu_layers=37, slots=slots,
                    device_memory_bytes=nv.nvmlDeviceGetMemoryInfo(handle).total,
                    os=platform.platform(), python=platform.python_version(),
                    nvml=importlib.metadata.version("nvidia-ml-py"),
                )
                yield engine
            finally:
                if proc.poll() is None:
                    proc.terminate()
                proc.wait(timeout=15)
                reader.join(timeout=3)
    finally:
        nv.nvmlShutdown()
