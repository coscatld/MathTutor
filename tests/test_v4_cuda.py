"""CPU-only tests for CUDA transport boundaries and restart behavior."""
import json
from types import SimpleNamespace

import pytest

from benchmarks.v4 import cuda, pipeline, run
from benchmarks.v4.data import lines
from mathtutor.application.reasoning_contract import prompt_for

QUESTION = "计算 3+5。\nA. 2\nB. 5\nC. 8\nD. 9\n只输出正确选项的一个大写字母。"


def reply(params, **overrides):
    return dict(dict(generation_settings=params, id_slot=params["id_slot"], tokens=[11, 12, 151645],
                     tokens_predicted=3, tokens_evaluated=42, stop=True, stop_type="eos",
                     content="<think>PRIVATE</think>\n答案：C", truncated=False), **overrides)


def test_native_chat_template_and_separate_trials(monkeypatch):
    plan = run.load_plan("cuda")
    assert plan["weights"] == "Q4_K_M" and plan["backend"] == "cuda"
    assert run.load_plan("mlx")["weights"] == "fp16"
    assert run.load_plan("mlx")["revision"] == run.REVISION
    engine = cuda.CudaQwen(0, plan, lambda: 1024)
    calls = []

    def request(endpoint, params):
        assert endpoint == "/completion"
        calls.append(params)
        return reply(params, **({} if params["n_predict"] == 2048 else {"content": "答案：C"}))

    monkeypatch.setattr(engine, "request", request)
    monkeypatch.setattr(cuda, "choose", lambda text, arm, policy: (
        ("tool", "C") if policy == "tool" else ("think" if arm == "adaptive" else arm, "")))
    q = [{"id": "sample", "text": QUESTION}]
    for arm in ("fast", "think", "adaptive"):
        rows, wall, peak = engine.run(q, arm, 10, None)
        assert rows[0]["prediction"] == "C" and "PRIVATE" not in json.dumps(rows)
        assert rows[0]["output_tokens"] == 2 and rows[0]["input_tokens"] == 42
        assert 0 < rows[0]["latency_ms"] <= wall and peak == 1024
    rows, _, _ = engine.run(q, "adaptive", 10, "tool")
    assert rows[0]["input_tokens"] == rows[0]["output_tokens"] == 0
    assert len(calls) == len({c["seed"] for c in calls}) == 3
    assert [c["n_predict"] for c in calls] == [512, 2048, 2048]
    prefix = f"<|im_start|>user\n{prompt_for(QUESTION)}<|im_end|>\n<|im_start|>assistant\n"
    assert calls[0]["prompt"] == prefix + "<think>\n\n</think>\n\n"
    assert calls[1]["prompt"] == calls[2]["prompt"] == prefix
    for c in calls:
        assert (c["top_p"], c["temperature"], c["top_k"], c["min_p"]) == (.95, .6, 20, 0)
        assert not c["cache_prompt"] and c["return_tokens"]


@pytest.mark.parametrize("changes", [
    {"truncated": True}, {"tokens_predicted": 4}, {"stop_type": "word"},
    {"stop_type": "limit"}, {"tokens": [1, 2, 3]}, {"id_slot": 1},
])
def test_unverifiable_native_usage_stops(changes):
    params = dict(id_slot=0, samplers=[], temperature=.6, top_p=.95, top_k=20,
                  min_p=0, seed=10, n_predict=2048)
    with pytest.raises(RuntimeError):
        cuda.decode(reply(params, **changes), params, True)
    capped = cuda.decode(reply(dict(params, n_predict=3), stop_type="limit",
                               tokens=[1, 2, 3]), dict(params, n_predict=3), True)
    assert capped == dict(capped=True, prediction="", input_tokens=42, output_tokens=3)


def test_exclusion_released_on_failure(tmp_path):
    lock = tmp_path/"active.lock"
    with pytest.raises(InterruptedError):
        with run.exclusive(lock):
            with pytest.raises(OSError):
                with run.exclusive(lock):
                    pytest.fail("Concurrent inference acquired lock")
            raise InterruptedError
    with run.exclusive(lock):
        assert lock.exists()


def test_partial_wave_restart_and_provenance(tmp_path):
    path = tmp_path/"tasks.jsonl"
    tasks = [dict(id=str(i), text=QUESTION) for i in range(2)]
    path.write_bytes(lines(tasks))
    plan = dict(seed=10, dev=dict(n=2, wave=1, arms=["fast", "think"]))
    calls = []

    def generate(subset, arm, seed, policy):
        if len(calls) == 1 and not getattr(engine, "resumed", False):
            raise ConnectionResetError
        calls.append((subset[0]["id"], arm))
        return [dict(id=subset[0]["id"], arm=arm, mode=arm, prediction="C", input_tokens=42,
                     output_tokens=3, capped=False, latency_ms=1.0)], 2., 150

    engine = SimpleNamespace(env={"backend": "mock"}, run=generate, warm=lambda: None)
    args = ("dev", tmp_path, engine, plan, tasks, path, None)
    with pytest.raises(ConnectionResetError):
        run.execute(*args)
    initial = (tmp_path/"dev-000-fast.json").read_bytes()
    engine.resumed = True
    run.execute(*args)
    run.execute(*args)
    assert (tmp_path/"dev-000-fast.json").read_bytes() == initial
    assert calls == [("0", "fast"), ("0", "think"), ("1", "think"), ("1", "fast")]
    engine.env = {"backend": "different"}
    with pytest.raises(RuntimeError, match="provenance"):
        run.execute(*args)


def test_no_recalibration_after_freeze(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "PUBLIC", tmp_path)
    monkeypatch.setattr(pipeline, "WORK", tmp_path)
    actions = []
    monkeypatch.setattr(pipeline, "step", lambda *args: actions.append(args))
    monkeypatch.setattr(pipeline, "infer", lambda split: actions.append(("infer", split)))
    (tmp_path/"test").mkdir()
    with pytest.raises(RuntimeError, match="without"):
        pipeline.experiment(False)
    (tmp_path/"freeze.json").touch()
    pipeline.experiment(False)
    assert actions[:3] == [("evidence", "freeze"), ("data", "test"), ("infer", "test")]
    assert not any("calibrate" in action or "dev" in action for action in actions)


def test_leaked_fields_are_not_archived():
    q = [{"id": "q"}]
    row = dict(id="q", arm="fast", mode="fast", prediction="C", capped=False, batch_ms=10.,
               latency_ms=9., input_tokens=42, output_tokens=1, content="PRIVATE")
    with pytest.raises(ValueError, match="Unexpected fields"):
        run.validate_wave([row], q, "fast")
