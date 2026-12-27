"""Run the upstream DeepTutor chat loop in a pinned, isolated interpreter.

See docs/eval/V3_DEEPTUTOR.md for setup and interpretation. Only the caller's
prompt enters the child. No answer key, scoring code, or tools are available.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import os
import select
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

REVISION = "37d9d984683e014a17c01751baf391dbe2933eec"
INSTALL = Path(__file__).resolve().parents[2] / "build/v3/deeptutor"


def _check_endpoint(base_url: str) -> None:
    url = urlsplit(base_url)
    if (url.scheme != "http" or url.hostname != "127.0.0.1" or not url.port
            or url.username is not None or url.password is not None
            or url.query or url.fragment or url.path != "/v1"):
        raise ValueError("Use a loopback endpoint http://127.0.0.1:PORT/v1")


def _check_checkout() -> None:
    path = INSTALL / "upstream"
    if not (INSTALL / ".venv/bin/python").is_file() or not (path / ".git").exists():
        raise FileNotFoundError("Install DeepTutor as in docs/eval/V3_DEEPTUTOR.md")

    def git(*args: str) -> str:
        return subprocess.check_output(["git", "-C", str(path), *args], text=True).strip()

    if git("rev-parse", "HEAD") != REVISION or git("status", "--porcelain"):
        raise RuntimeError(f"Expected clean HKUDS/DeepTutor checkout at {REVISION}")


class DeepTutor:
    """One synchronous parent, one persistent worker, fresh conversation per ask."""

    def __init__(self, *, base_url: str = "http://127.0.0.1:18767/v1",
                 model: str = "Qwen3-4B", max_tokens: int = 1,
                 timeout: float = 120, language: str = "zh"):
        self.base_url = base_url.rstrip("/")
        _check_endpoint(self.base_url)
        if not isinstance(max_tokens, int) or max_tokens < 1 or timeout <= 0:
            raise ValueError("Expected positive token and timeout limits")
        if language not in {"zh", "en"}:
            raise ValueError("Expected language zh or en")
        self.model, self.max_tokens = model, max_tokens
        self.timeout, self.language = timeout, language
        self._process = None

    def __enter__(self) -> DeepTutor:
        _check_checkout()
        self._home = tempfile.TemporaryDirectory(prefix="run-", dir=INSTALL)
        home = self._home.name
        worker = [str(INSTALL / ".venv/bin/python"), "-I", "-B", str(Path(__file__).resolve()),
                  "--worker", self.base_url, self.model, str(self.max_tokens), self.language]
        try:
            self._process = subprocess.Popen(
                worker, cwd=home, text=True, encoding="utf-8", bufsize=1,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                env={"PATH": os.defpath, "HOME": home, "DEEPTUTOR_HOME": home, "TMPDIR": home},
            )
            if self._read() != {"ready": REVISION}:
                raise RuntimeError("DeepTutor worker handshake failed")
        except BaseException:
            self.close()
            raise
        return self

    def _read(self) -> dict:
        pipe = self._process.stdout
        if not select.select([pipe], [], [], self.timeout)[0]:
            self.close()
            raise TimeoutError("DeepTutor exceeded the per-request timeout")
        line = pipe.readline()
        if not line:
            raise RuntimeError("DeepTutor worker stopped unexpectedly")
        data = json.loads(line)
        if "error" in data:
            raise RuntimeError(f"DeepTutor worker: {data['error']}")
        return data

    def ask(self, prompt: str) -> dict:
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("Expected a nonempty prompt string")
        if self._process is None:
            raise RuntimeError("Open the DeepTutor context manager first")
        self._process.stdin.write(json.dumps(prompt, ensure_ascii=False) + "\n")
        self._process.stdin.flush()
        return self._read()

    def close(self) -> None:
        if self._process is not None:
            proc, self._process = self._process, None
            with contextlib.suppress(BrokenPipeError):
                proc.stdin.close()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
            proc.stdout.close()
        if hasattr(self, "_home"):
            self._home.cleanup()

    def __exit__(self, *exc) -> None:
        self.close()


def _digest(value: object) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


async def _worker(base_url: str, model: str, budget: int, language: str, out) -> None:
    _check_endpoint(base_url)
    upstream = INSTALL / "upstream"
    sys.path.insert(0, str(upstream))
    import httpx
    import openai
    from deeptutor.agents.chat.agentic_pipeline import AgenticChatPipeline
    from deeptutor.capabilities.setup.binding import mark_intro_shown
    from deeptutor.core.context import UnifiedContext, WorkspaceRuntimeContext
    from deeptutor.runtime.registry.tool_registry import ToolRegistry
    from deeptutor.runtime.stream_bus import StreamBus
    from deeptutor.services.llm.config import LLMConfig, set_scoped_llm_config

    # Keep the one-time onboarding notice out of the first scored prompt.
    mark_intro_shown()
    set_scoped_llm_config(LLMConfig(
        model=model, api_key="local", base_url=base_url, max_tokens=budget,
        reasoning_effort="none", temperature=0.0,
    ))

    def send(data: dict) -> None:
        print(json.dumps(data, ensure_ascii=False), file=out, flush=True)

    async def audit(request: httpx.Request) -> None:
        if str(request.url) != base_url + "/chat/completions" or request.method != "POST":
            raise RuntimeError("Unexpected endpoint")
        trace["calls"] += 1
        if trace["calls"] > 1:
            raise RuntimeError("Second request blocked by single-call budget")
        body = json.loads(request.content)
        if (body.get("tools") or body["model"] != model or body["max_tokens"] != budget
                or body["temperature"] != 0 or body.get("enable_thinking")):
            raise RuntimeError("DeepTutor request violates the evaluation protocol")
        messages = body["messages"]
        trace.update(
            request_sha256=_digest(body), system_sha256=_digest(messages[0]["content"]),
            prefix_sha256=_digest(messages[:-1]), message_count=len(messages),
        )

    class BudgetedChat(AgenticChatPipeline):
        # DeepTutor's default answer budget has a floor of 256 tokens.
        @property
        def loop_max_tokens(self):
            return budget

        def _build_openai_client(self):
            return client

    transport = httpx.AsyncClient(trust_env=False, event_hooks={"request": [audit]})
    async with openai.AsyncOpenAI(
        api_key="local", base_url=base_url, max_retries=0, http_client=transport,
    ) as client:
        send({"ready": REVISION})
        for index, line in enumerate(sys.stdin):
            start = time.monotonic()
            trace = dict(revision=REVISION, model=model, language=language, tools=[],
                         max_tokens=budget, calls=0, temperature=0.0)
            try:
                prompt = json.loads(line)
                pipeline = BudgetedChat(language=language, max_rounds=1, temperature=0.0,
                                        max_tokens=budget)
                pipeline.registry = ToolRegistry()
                context = UnifiedContext(
                    session_id=f"eval_{index}", user_message=prompt, language=language,
                    enabled_tools=[], allowed_builtin_tools=[],
                )
                context.runtime.workspace = WorkspaceRuntimeContext()
                stream = StreamBus()
                try:
                    result = await pipeline.run(context, stream)
                finally:
                    await stream.close()
                if (trace["calls"] != 1 or result["rounds"] != 1
                        or result["tool_steps"] or not result["completed"]):
                    raise RuntimeError("Expected one completed tool-free model call")
                trace.update(text=result["response"], engine=result["engine"],
                             rounds=result["rounds"], tool_steps=result["tool_steps"],
                             elapsed_ms=round(1000 * (time.monotonic() - start), 3),
                             usage={k: v for k, v in (pipeline.usage.summary() or {}).items() if k != "total_cost_usd"})
                send(trace)
            except Exception as exc:
                send({"error": f"{type(exc).__name__}: {exc}"[:500]})


if __name__ == "__main__":
    if len(sys.argv) != 6 or sys.argv[1] != "--worker":
        raise SystemExit("Import DeepTutor from benchmarks.v3.deeptutor_adapter")
    with contextlib.redirect_stdout(sys.stderr):
        asyncio.run(_worker(sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5], sys.__stdout__))
