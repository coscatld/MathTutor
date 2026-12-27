"""Check the live choice dispatcher and both transports without a network or weights."""
import asyncio
import json
import sqlite3
from contextlib import closing

import httpx
import pytest

from mathtutor.api.product_state import get_product_state
from mathtutor.application import adaptive_reasoning
from mathtutor.application.choice_math import solve_choice
from mathtutor.application.reasoning_contract import FAST_TOKENS, THINK_TOKENS, TOP_K, TOP_P, TEMP, prompt_for
from mathtutor.application.tutor_runtime import current_turn, request_token_estimate, stream_preview
from mathtutor.application.v3_pedagogy import STEP_REVIEW_PROMPT
from mathtutor.domain.turn_result import FinishReason, TutorTurnResult
from mathtutor.infrastructure.generative_gateway import (
    GenerativeModelGateway, ModelRole, OllamaProviderAdapter, OpenAICompatibleProvider, model_calls_blocked,
)
from mathtutor.infrastructure.tutor_chat import TutorChatResponder
from test_tutor_p0 import client_at, count, send, summary

WS = "/api/v2/math-tutor/ws"
QUESTION = "已知 x+y=11，x-y=7，求 x+y 的平方？\nA. 81\nB. 90\nC. 121\nD. 16\n只输出正确选项的一个大写字母。"
EXACT = "已知复数 z=4+5i，求 z 的实部。\nA. 2\nB. 4\nC. 5\nD. 9\n只输出正确选项的一个大写字母。"
SECRET = "private-model-output"
ROLE = ModelRole.TUTOR_WRITER


def _policy(monkeypatch, *, think):
    # Test the real scoring and threshold branch without assuming the fitted threshold.
    fixture = dict(version=adaptive_reasoning.VERSION, features=adaptive_reasoning.FEATURE_NAMES,
                   threshold=0.25, weights=[0.0] * len(adaptive_reasoning.FEATURE_NAMES),
                   intercept=0.25 if think else 0.24)
    monkeypatch.setattr(adaptive_reasoning, "_packaged_policy", lambda: fixture)


def _bind(gateway, protocol, reply, *, model=None, provider_id="custom"):
    requests = []

    async def key():
        return "test-api-key"

    def handle(request):
        requests.append(request)
        return reply(request)

    opts = dict(base_url="http://127.0.0.1:1234", transport=httpx.MockTransport(handle))
    if protocol == "ollama":
        provider = OllamaProviderAdapter(model=model or "qwen3:4b-q4_K_M", **opts)
    else:
        provider = OpenAICompatibleProvider(model=model or "Qwen/Qwen3-4B", provider_id=provider_id,
                                            api_key_resolver=key, **opts)
    gateway.register_provider(ROLE, provider)
    return requests


def _vllm(text, *, reason="stop", usage=True, **fields):
    item = dict(message=dict(role="assistant", content=text, reasoning_content=SECRET, **fields),
                finish_reason=reason)
    data = {"choices": [item]}
    if usage:
        data["usage"] = {"prompt_tokens": 97, "completion_tokens": 234}
    return httpx.Response(200, json=data)


def _ollama(text):
    return httpx.Response(200, json=dict(message=dict(role="assistant", content=text, thinking=SECRET),
                                        done=True, done_reason="stop", prompt_eval_count=97, eval_count=234))


@pytest.mark.parametrize("protocol,think", [
    ("ollama", True), ("ollama", False), ("vllm", True), ("vllm", False),
])
def test_choice_wire_scope_budget_and_private_channel(tmp_path, monkeypatch, caplog, protocol, think):
    assert solve_choice(QUESTION) is None and solve_choice(EXACT) == "B"
    monkeypatch.setenv("MATHTUTOR_QWEN3_BACKEND", "vllm")
    _policy(monkeypatch, think=think)
    db = tmp_path / "choice.db"
    limit = THINK_TOKENS if think else FAST_TOKENS
    with client_at(db) as client, client.websocket_connect(WS) as ws:
        def reply(_):
            if protocol == "ollama":
                return _ollama("11²=121。答案：C")
            body = "11²=121。\n答案：C"
            return _vllm(f"<think>{SECRET} 答案：B</think>{body}" if think else body)

        requests = _bind(get_product_state().gateway, protocol, reply)
        direct = send(ws, "send_message", "exact", {"text": EXACT})
        assert direct[-2]["payload"]["final_text"] == "B" and not requests
        frames = send(ws, "send_message", "adaptive", {"text": QUESTION})
        assert frames[-2]["event_type"] == "assistant_complete"
        result = frames[-2]["payload"]
        assert result["final_text"] == "C" and "不计分" in result["verification_notice"]
        assert result["steps_used"] == 1 and not result["grace_call_used"]
        assert result["input_tokens"] == 97 and result["output_tokens"] == 234
        assert len(requests) == 1
        request, = requests
        body = json.loads(request.content)
        assert request.extensions["timeout"]["read"] == (300 if think else 30)
        assert request.extensions["timeout"]["connect"] == 30
        assert body["stream"] is False and "tools" not in body
        assert body["messages"] == [{"role": "user", "content": prompt_for(QUESTION)}]
        params = dict(temperature=TEMP, top_p=TOP_P, top_k=TOP_K)
        if protocol == "ollama":
            assert request.url.path == "/api/chat" and "authorization" not in request.headers
            assert body["think"] is think and body["options"] == dict(**params, num_predict=limit)
        else:
            assert request.url.path == "/chat/completions" and request.headers["authorization"] == "Bearer test-api-key"
            assert body["chat_template_kwargs"] == {"enable_thinking": think}
            assert all(body[k] == v for k, v in params.items()) and body["max_tokens"] == limit
        assert count(db, "learning_events") == count(db, "attempt_assessments") == 0
        with closing(sqlite3.connect(db)) as conn:
            traces = {key: json.loads(info)["choice_reasoning"] for key, info in
                      conn.execute("SELECT turn_id,details FROM turn_traces")}
            stored = "\n".join(conn.iterdump())
        assert traces["exact"] == {"mode": "tool", "max_tokens": 0}
        assert traces["adaptive"]["mode"] == ("think" if think else "fast")
        assert traces["adaptive"]["threshold"] == 0.25
        public = json.dumps([frames, summary(client)], ensure_ascii=False) + stored + caplog.text
        for forbidden in [SECRET, "11²=121", "<think>", "test-api-key"]:
            assert forbidden not in public


@pytest.mark.parametrize("content,reason,answer", [
    (f"{SECRET}</think>答案：D", "stop", "D"),
    (f"<think>{SECRET}\n答案：B", "stop", ""),
    ("<think>one<think>two</think>答案：B", "stop", ""),
    ("<think>x</think><think>y</think>答案：B", "stop", ""),
    ("<think>答案：B</think>", "stop", ""),
    ("答案：B\n答案：C", "stop", ""),
    ("答案：C", "length", ""),
    ("答案：C", "max_tokens", ""),
    ("答案：C", "tool_calls", ""),
    ("答案：C", "unknown", ""),
    ("", "length", ""),
])
async def test_private_content_cannot_trigger_streaming_or_a_grace_continuation(
        monkeypatch, content, reason, answer):
    monkeypatch.setenv("MATHTUTOR_QWEN3_BACKEND", "vllm")
    _policy(monkeypatch, think=True)
    gateway = GenerativeModelGateway()
    requests = _bind(gateway, "vllm", lambda _: _vllm(content, reason=reason))
    turn = TutorTurnResult()
    token = current_turn.set(turn)
    preview = stream_preview.set(lambda *_: pytest.fail("classification cannot emit a preview"))
    try:
        assert await gateway.adaptive_choice(QUESTION) == answer
        assert turn.steps_used == 1 and turn.output_tokens == 234
        assert len(requests) == 1 and not turn.final_text
        if reason in {"length", "max_tokens"}:
            assert turn.finish_reason == FinishReason.TOKEN_LIMIT
        assert SECRET not in str(turn.__dict__)
    finally:
        current_turn.reset(token)
        stream_preview.reset(preview)


@pytest.mark.parametrize("protocol,model,enabled,provider_id", [
    ("vllm", "Qwen/Qwen3-4B", False, "custom"),
    ("vllm", "Qwen/Qwen3-4B-Instruct-2507", True, "custom"),
    ("vllm", "Qwen/Qwen3-4B-Thinking-2507", True, "custom"),
    ("vllm", "Qwen/Qwen3-4B", True, "openai"),
    ("ollama", "qwen3:4b-instruct-2507", True, "ollama"),
    ("ollama", "qwen3:8b", True, "ollama"),
])
async def test_other_providers_keep_legacy_messages_and_parameters(monkeypatch, protocol, model, enabled, provider_id):
    monkeypatch.setenv("MATHTUTOR_QWEN3_BACKEND", "vllm" if enabled else "")
    gateway = GenerativeModelGateway()
    requests = _bind(gateway, protocol, lambda _: _ollama("A") if protocol == "ollama" else _vllm("A"),
                     model=model, provider_id=provider_id)
    assert await TutorChatResponder(gateway).classify_math(QUESTION, instruction="") == "A"
    request, = requests
    body = json.loads(request.content)
    assert body["messages"] == [{"role": "user", "content": QUESTION}]
    assert not set(body).intersection({"chat_template_kwargs", "think", "thinking", "top_k"})
    assert (body["options"]["num_predict"] if protocol == "ollama" else body["max_tokens"]) == 16


async def test_first_error_keeps_its_original_review_task_and_prompt(monkeypatch):
    _policy(monkeypatch, think=True)
    gateway = GenerativeModelGateway()
    requests = _bind(gateway, "ollama", lambda _: _ollama("2"))
    text = "Check the following numbered calculations."
    assert await TutorChatResponder(gateway).classify_math(text, instruction=STEP_REVIEW_PROMPT) == "2"
    body = json.loads(requests[0].content)
    assert body["messages"] == [{"role": "system", "content": STEP_REVIEW_PROMPT},
                                {"role": "user", "content": text}]
    assert "think" not in body and body["options"]["num_predict"] == 16


async def test_shared_cap_missing_usage_and_daily_disablement(monkeypatch):
    monkeypatch.setenv("MATHTUTOR_QWEN3_BACKEND", "vllm")
    _policy(monkeypatch, think=True)
    gateway = GenerativeModelGateway()
    requests = _bind(gateway, "vllm", lambda _: _vllm("D", usage=False))
    block = model_calls_blocked.set(True)
    try:
        assert await gateway.adaptive_choice(QUESTION) is None
        assert not requests
    finally:
        model_calls_blocked.reset(block)
    count_input = request_token_estimate([{"role": "user", "content": prompt_for(QUESTION)}])
    turn = TutorTurnResult(max_total_tokens=count_input + 117)
    token = current_turn.set(turn)
    try:
        assert await gateway.adaptive_choice(QUESTION) == "D"
        assert json.loads(requests[0].content)["max_tokens"] == 117
        assert turn.usage_estimated and turn.input_tokens == count_input and turn.output_tokens == 117
        with pytest.raises(RuntimeError, match="token budget"):
            await gateway.adaptive_choice(QUESTION)
        assert len(requests) == 1
    finally:
        current_turn.reset(token)


def test_rejected_transport_never_retries_or_exposes_provider_body(tmp_path, monkeypatch, caplog):
    monkeypatch.setenv("MATHTUTOR_QWEN3_BACKEND", "vllm")
    with client_at(tmp_path / "rejected.db") as client, client.websocket_connect(WS) as ws:
        requests = _bind(get_product_state().gateway, "vllm", lambda _: httpx.Response(400, text=SECRET))
        frames = send(ws, "send_message", "failed", {"text": QUESTION})
        assert len(requests) == 1
        assert frames[-2]["event_type"] == "assistant_error"
        assert SECRET not in json.dumps(frames) + caplog.text


async def test_private_answer_must_be_separate_from_reasoning(monkeypatch):
    _policy(monkeypatch, think=True)
    gateway = GenerativeModelGateway()

    def unseparated(_):
        # A provider that puts the thought in content but omits </think>
        # must not pass a candidate from its last line to the student.
        return httpx.Response(200, json=dict(message={"content": SECRET + "\n答案：A"},
                                            done=True, done_reason="stop"))

    _bind(gateway, "ollama", unseparated)
    assert await gateway.adaptive_choice(QUESTION) == ""


async def test_thinking_timeout_is_scoped_and_cannot_trigger_another_call(monkeypatch):
    gateway = GenerativeModelGateway()
    waits = []
    native_wait_for = asyncio.wait_for

    async def record_wait(aw, timeout):
        waits.append(timeout)
        return await native_wait_for(aw, timeout=timeout)

    monkeypatch.setattr(asyncio, "wait_for", record_wait)
    requests = _bind(gateway, "ollama", lambda _: _ollama("C"))
    for think in (True, False):
        _policy(monkeypatch, think=think)
        token = current_turn.set(TutorTurnResult())
        try:
            assert await gateway.adaptive_choice(QUESTION) == "C"
        finally:
            current_turn.reset(token)
    assert waits == [300, 60]
    assert [req.extensions["timeout"]["read"] for req in requests] == [300, 30]

    _policy(monkeypatch, think=True)
    timeouts = []

    async def timeout(request):
        timeouts.append(request.extensions["timeout"]["read"])
        raise httpx.ReadTimeout("timeout")

    provider = OllamaProviderAdapter(model="qwen3:4b", base_url="http://127.0.0.1:1234",
                                     transport=httpx.MockTransport(timeout), timeout_seconds=15)
    gateway.register_provider(ROLE, provider)
    turn = TutorTurnResult()
    token = current_turn.set(turn)
    try:
        with pytest.raises(httpx.ReadTimeout):
            await gateway.adaptive_choice(QUESTION)
        assert timeouts == [15] and turn.steps_used == 1
        assert turn.finish_reason == FinishReason.TIMEOUT and not turn.final_text
    finally:
        current_turn.reset(token)


async def test_thinking_is_cancellable_without_revealing_or_resuming_partial_text(monkeypatch):
    gateway = GenerativeModelGateway()
    _policy(monkeypatch, think=True)
    started, cancelled = asyncio.Event(), asyncio.Event()

    async def pending(request):
        assert json.loads(request.content)["think"] is True
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()

    gateway.register_provider(ROLE, OllamaProviderAdapter(
        model="qwen3:4b", base_url="http://127.0.0.1:1234", transport=httpx.MockTransport(pending),
    ))
    turn = TutorTurnResult()
    token = current_turn.set(turn)
    try:
        task = asyncio.create_task(gateway.adaptive_choice(QUESTION))
        await asyncio.wait_for(started.wait(), timeout=5)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert cancelled.is_set() and turn.steps_used == 1 and not turn.final_text
    finally:
        current_turn.reset(token)
