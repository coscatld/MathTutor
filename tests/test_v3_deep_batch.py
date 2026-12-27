"""All fixtures are synthetic. The loopback sink cannot forward requests."""
from __future__ import annotations

import copy
import json

import pytest

from benchmarks.v3 import deep_batch as bridge

needs_deeptutor = pytest.mark.skipif(
    not (bridge.adapter.INSTALL / ".venv/bin/python").is_file(),
    reason="Optional upstream DeepTutor environment is absent",
)


def test_no_prompts_creates_no_work():
    assert bridge.collect([], 192) == []
    assert bridge.replay([], [], [], 192) == []


@pytest.mark.parametrize("prompts,budget", [([""], 192), ("bad", 192), (["hello"], 1),
                                            (["hello"], 192.0), ([{"answer": "tag"}], 192)])
def test_reject_bad_prompt_or_protocol(prompts, budget):
    with pytest.raises(ValueError):
        bridge.collect(prompts, budget)


@pytest.mark.parametrize("messages,outputs", [
    ([], ["reply"]), ([[{}]], []), ([None], ["reply"]), ([[{}]], [None]), (None, None),
])
def test_reject_unpaired_outputs(messages, outputs):
    with pytest.raises(ValueError):
        bridge.replay(["message"], messages, outputs, 192)


def _request():
    return dict(model="Qwen3-4B", max_tokens=192, temperature=0, stream=True,
                enable_thinking=False, messages=[dict(role="system", content="context"),
                                                 dict(role="user", content="message")])


def test_sink_has_no_second_call_and_no_answer_in_request():
    body = _request()
    with bridge._Sink(("127.0.0.1", 0), bridge._Handler) as sink:
        sink.begin(0, body["messages"], "model_reply", 192)
        assert b"model_reply" in sink.accept_body(body)
        assert "model_reply" not in str(sink.received)
        with pytest.raises(bridge.BatchMismatch, match="duplicate"):
            sink.accept_body(body)


@pytest.mark.parametrize("changes", [
    {"tools": ["calculator"]}, {"model": "unexpected"}, {"temperature": 0.2},
    {"enable_thinking": True}, {"max_tokens": 193}, {"stream": False},
    {"messages": [{"role": "system"}, {"role": "assistant"}, {"role": "user"}]},
])
def test_sink_rejects_history_tools_and_other_protocol_changes(changes):
    with bridge._Sink(("127.0.0.1", 0), bridge._Handler) as sink:
        sink.begin(0, None, "example", 192)
        with pytest.raises(bridge.BatchMismatch):
            sink.accept_body({**_request(), **changes})
        assert sink.received is None


@needs_deeptutor
def test_upstream_chat_roundtrip_pins_date_and_handles_empty(caplog):
    prompts = [f"独立测试消息 {tag}。" for tag in ("alpha", "beta", "gamma")]
    messages = bridge.collect(prompts, 192)
    assert len(messages) == 3
    assert all(msgs[0]["role"] == "system" for msgs in messages)
    assert all("2026年12月27日" in str(msgs[:-1]) for msgs in messages)
    assert all(prompt in msgs[-1]["content"] for prompt, msgs in zip(prompts, messages))
    assert "alpha" not in str(messages[1])
    assert bridge._PLACEHOLDER not in str(messages)
    # Simulate a capture persisted to JSON by a separate inference process.
    persisted = json.loads(json.dumps(messages, ensure_ascii=False))
    outputs = ["这是模拟的第一条回复。", "", "最终答案为 C"]
    assert bridge.replay(prompts, persisted, outputs, 192) == outputs
    assert "blank_output counted_wrong relay_calls=1 retry_calls=0" in caplog.text
    assert persisted == messages


@needs_deeptutor
def test_replay_rejects_even_one_added_space_in_system_prompt():
    prompts = ["仅用于消息校验。"]
    messages = copy.deepcopy(bridge.collect(prompts, 192))
    messages[0][0]["content"] += " "
    with pytest.raises(bridge.BatchMismatch, match="row 0: messages differ from capture"):
        bridge.replay(prompts, messages, ["should not be delivered"], 192)
