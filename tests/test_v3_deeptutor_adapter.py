"""Transport tests. Integration uses an in-process mock, never a live model."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from benchmarks.v3.deeptutor_adapter import DeepTutor, INSTALL, REVISION


@pytest.mark.parametrize("url", [
    "https://api.example.org/v1", "http://127.0.0.1:8000/v1?other",
    "http://user@127.0.0.1:8000/v1", "http://127.0.0.1.evil.com:8000/v1",
])
def test_local_only(url):
    with pytest.raises(ValueError):
        DeepTutor(base_url=url)


def test_input_contains_only_prompt():
    tutor = DeepTutor()
    with pytest.raises(ValueError):
        tutor.ask({"answer": "never forward this"})
    with pytest.raises(ValueError):
        tutor.ask("")
    with pytest.raises(RuntimeError):
        tutor.ask("No worker started")


@pytest.fixture
def mock_provider():
    calls = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            calls.append((self.path, body))
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            token = "B" if body["max_tokens"] == 1 else "这是模拟回复。"
            chunk = {
                "id": "mock", "created": 77, "object": "chat.completion.chunk",
                "model": "Qwen3-4B",
                "choices": [{"index": 0, "delta": {"content": token}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 70, "completion_tokens": 1, "total_tokens": 71},
            }
            self.wfile.write(("data: " + json.dumps(chunk) + "\n\ndata: [DONE]\n\n").encode())

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/v1", calls
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


@pytest.mark.skipif(not (INSTALL / ".venv/bin/python").exists(),
                    reason="Optional pinned DeepTutor environment is absent")
@pytest.mark.parametrize("budget,expected", [(1, "B"), (128, "这是模拟回复。")])
def test_official_chat_mock_roundtrip(mock_provider, budget, expected):
    endpoint, calls = mock_provider
    with DeepTutor(base_url=endpoint, max_tokens=budget) as tutor:
        first = tutor.ask("仅用于测试的一条消息 031。")
        second = tutor.ask("模拟消息 189。")
    assert len(calls) == 2
    assert first["text"] == second["text"] == expected
    assert first["system_sha256"] == second["system_sha256"]
    assert first["prefix_sha256"] == second["prefix_sha256"]
    assert first["request_sha256"] != second["request_sha256"]
    assert "031" not in calls[1][1]["messages"][-1]["content"]
    assert "仅用于测试的一条消息 031。" not in str(calls[1][1]["messages"])
    for (path, body), trace in zip(calls, [first, second]):
        assert path == "/v1/chat/completions"
        assert body["messages"][0]["role"] == "system"
        assert body["messages"][-1]["role"] == "user"
        assert not body.get("tools")
        assert body["max_tokens"] == budget
        assert body["temperature"] == 0
        assert body["enable_thinking"] is False
        assert body["stream"] is True
        assert trace["revision"] == REVISION
        assert trace["calls"] == trace["rounds"] == 1
        assert trace["tool_steps"] == 0
        assert trace["usage"]["prompt_tokens"] == 70
        assert trace["engine"] == "agent_loop"
