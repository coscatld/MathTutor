"""Batch bridge for pinned upstream DeepTutor Chat, with no inference client.

collect() drives the real pipeline against a loopback sink. Discard all its
placeholder replies. Generate one MLX output for each captured messages list
externally, then pass those outputs to replay(). Keep raw messages private.
"""

from __future__ import annotations

import asyncio
import contextlib
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading

if __package__:
    from . import deeptutor_adapter as adapter
else:
    # The child uses isolated Python (-I) and does not load MathTutor.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import deeptutor_adapter as adapter

LOG = logging.getLogger(__name__)
DATE = "2026-12-27"
MODEL = "Qwen3-4B"
MAX_TOKENS = 192
_PLACEHOLDER = "消息采集完成。"


class BatchMismatch(RuntimeError):
    """The replay diverged from the capture or violated the one-call contract."""


class _BatchChat(adapter.DeepTutor):
    def __enter__(self):
        # Same isolated runtime and pipe contract as DeepTutor, with this
        # module as the child entry point to pin the prompt calendar.
        adapter._check_checkout()
        self._home = tempfile.TemporaryDirectory(prefix="batch-", dir=adapter.INSTALL)
        home = self._home.name
        try:
            self._process = subprocess.Popen(
                [str(adapter.INSTALL / ".venv/bin/python"), "-I", "-B",
                 str(Path(__file__).resolve()), "--worker", self.base_url, str(self.max_tokens)],
                cwd=home, text=True, encoding="utf-8", bufsize=1,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                env={"PATH": os.defpath, "HOME": home, "DEEPTUTOR_HOME": home, "TMPDIR": home},
            )
            if self._read() != {"ready": adapter.REVISION}:
                raise RuntimeError("DeepTutor worker handshake failed")
        except BaseException:
            self.close()
            raise
        return self


def _worker(url: str, budget: int):
    sys.path.insert(0, str(adapter.INSTALL / "upstream"))
    from deeptutor.agents.loop import prompt_blocks

    class EvaluationClock(datetime):
        @classmethod
        def now(cls, tz=None):
            noon = cls.fromisoformat(f"{DATE}T12:00:00")
            return noon if tz is None else noon.astimezone(tz)

    # Only the day used in the upstream runtime prompt is pinned. Timers,
    # host time, and the upstream template and its formatting are untouched.
    prompt_blocks.datetime = EvaluationClock
    asyncio.run(adapter._worker(url, MODEL, budget, "zh", sys.__stdout__))


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode()


class _Sink(HTTPServer):
    """One pending question at a time. No forwarding and no model calls."""

    def begin(self, index, expected, output, budget):
        self.index = index
        self.expected = expected
        self.output = output
        self.budget = budget
        self.received = None
        self.requests = 0
        self.error = None

    def accept_body(self, body):
        self.requests += 1
        if self.requests != 1:
            raise BatchMismatch("duplicate request")
        if (body["model"] != MODEL or body["temperature"] != 0 or body["max_tokens"] != self.budget
                or body.get("tools") or body.get("enable_thinking") is not False
                or body.get("stream") is not True):
            raise BatchMismatch("model, tool or generation settings changed")
        messages = body["messages"]
        if (not messages or messages[0]["role"] != "system" or messages[-1]["role"] != "user"
                or any(m["role"] not in {"system", "user"} for m in messages)):
            raise BatchMismatch("unexpected history or tool messages")
        if self.expected is not None and _canonical(messages) != _canonical(self.expected):
            raise BatchMismatch("messages differ from capture")
        self.received = body
        # MLX has already stopped at its budget. Do not request a continuation.
        parts = []
        for delta, reason in (({"role": "assistant", "content": self.output}, None), ({}, "stop")):
            chunk = dict(id=f"batch-{self.index}", model=MODEL, created=0,
                         object="chat.completion.chunk",
                         choices=[dict(index=0, delta=delta, finish_reason=reason)])
            parts.append(b"data: " + _canonical(chunk) + b"\n\n")
        return b"".join(parts) + b"data: [DONE]\n\n"


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        try:
            if self.path != "/v1/chat/completions":
                raise BatchMismatch("unexpected endpoint")
            size = int(self.headers["Content-Length"])
            if not 0 < size < 4_194_304:
                raise BatchMismatch("invalid request size")
            data = self.server.accept_body(json.loads(self.rfile.read(size)))
        except Exception as exc:
            self.server.error = str(exc) if isinstance(exc, BatchMismatch) else "invalid request"
            self.send_error(400)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def _phase(prompts, max_tokens, messages=None, outputs=None):
    if type(max_tokens) is not int or max_tokens != MAX_TOKENS:
        raise ValueError(f"This protocol requires exactly {MAX_TOKENS} tokens")
    if not isinstance(prompts, list) or any(not isinstance(p, str) or not p.strip() for p in prompts):
        raise ValueError("Expected a list of nonempty prompts")
    capturing = messages is None
    if not capturing and (not isinstance(messages, list) or not isinstance(outputs, list)
                          or len(messages) != len(prompts) or len(outputs) != len(prompts)
                          or any(not isinstance(m, list) or not m for m in messages)
                          or any(not isinstance(o, str) for o in outputs)):
        raise ValueError("One messages list and one output string are required per prompt")
    result = []
    if not prompts:
        return result
    with _Sink(("127.0.0.1", 0), _Handler) as sink:
        thread = threading.Thread(target=sink.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{sink.server_port}/v1"
            with _BatchChat(base_url=url, model=MODEL, max_tokens=max_tokens) as chat:
                for i, prompt in enumerate(prompts):
                    expected = None if capturing else messages[i]
                    output = _PLACEHOLDER if capturing else outputs[i]
                    sink.begin(i, expected, output, max_tokens)
                    try:
                        trace = chat.ask(prompt)
                    except RuntimeError as exc:
                        if sink.error:
                            raise BatchMismatch(f"row {i}: {sink.error}") from exc
                        if (output.strip() or sink.requests != 1 or sink.received is None
                                or not str(exc).startswith("DeepTutor worker:")):
                            raise
                        # Upstream may reject a blank answer. Its HTTP audit blocks
                        # retries before transport. An empty answer still scores zero.
                        trace = None
                    if sink.error or sink.requests != 1 or sink.received is None:
                        raise BatchMismatch(f"row {i}: expected one verified request")
                    if trace is not None and (
                        trace["request_sha256"] != adapter._digest(sink.received)
                        or trace["calls"] != 1 or trace["rounds"] != 1 or trace["tool_steps"]
                    ):
                        raise BatchMismatch(f"row {i}: inconsistent worker trace")
                    if capturing:
                        result.append(sink.received["messages"])
                    elif not output.strip():
                        LOG.warning("row=%d blank_output counted_wrong relay_calls=1 retry_calls=0", i)
                        result.append("")
                    else:
                        result.append(trace["text"])
        finally:
            sink.shutdown()
            thread.join()
    return result


def collect(prompts: list[str], max_tokens: int = MAX_TOKENS) -> list[list[dict]]:
    """Return complete upstream requests, excluding the unscored placeholder."""
    return _phase(prompts, max_tokens)


def replay(prompts: list[str], messages: list[list[dict]], outputs: list[str],
           max_tokens: int = MAX_TOKENS) -> list[str]:
    """Return upstream final responses only if every reconstructed request matches."""
    if messages is None or outputs is None:
        raise ValueError("Replaying requires both captured messages and MLX outputs")
    return _phase(prompts, max_tokens, messages, outputs)


if __name__ == "__main__":
    if len(sys.argv) != 4 or sys.argv[1] != "--worker":
        raise SystemExit("Import collect and replay from benchmarks.v3.deep_batch")
    with contextlib.redirect_stdout(sys.stderr):
        _worker(sys.argv[2], int(sys.argv[3]))
