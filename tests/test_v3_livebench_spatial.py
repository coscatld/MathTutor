"""Mock post requests only; the spatial benchmark is not downloaded in CI."""
from __future__ import annotations


import httpx
import pytest

from benchmarks.v3 import livebench_spatial as spatial


@pytest.fixture
def mock_model(monkeypatch):
    original = httpx.post
    requests = []

    def respond(url, **kwargs):
        if url != spatial.SERVER:
            return original(url, **kwargs)
        body = kwargs["json"]
        requests.append(body)
        request = httpx.Request("POST", url)
        return httpx.Response(200, request=request, json={
            "model": spatial.MODEL, "revision": spatial.REVISION,
            "id": "mock", "created": 50,
            "choices": [{"finish_reason": "length" if len(requests) == 2 else "stop",
                         "message": {"role": "assistant", "content": "A simulated reply."}}],
            "usage": {"prompt_tokens": 33, "completion_tokens": 5, "total_tokens": 38},
        })

    monkeypatch.setattr(httpx, "post", respond)
    return requests


def test_relay_stops_second_call(mock_model):
    with spatial.relay() as (server, endpoint):
        server.begin()
        body = {"model": spatial.MODEL, "temperature": 0, "messages": [], "max_tokens": 128}
        response = httpx.post(f"{endpoint}/chat/completions", json=body, trust_env=False)
        assert response.status_code == 200
        response = httpx.post(f"{endpoint}/chat/completions", json=body, trust_env=False)
        assert response.status_code == 400
    assert len(mock_model) == 1


@pytest.mark.skipif(not (spatial.INSTALL / ".venv/bin/python").exists(),
                    reason="Optional pinned DeepTutor environment is absent")
def test_three_arms_including_truncation(mock_model, monkeypatch):
    monkeypatch.setenv("MATHTUTOR_DISABLE_BANK_LOOKUP", "1")
    item = {"id_sha256": "mock", "text": "This is only a transport test. Please reply briefly."}
    with spatial.relay() as (server, url), spatial.DeepTutor(
        base_url=url, max_tokens=128, language="en"
    ) as deep:
        rows = [spatial.run_turn(server, url, deep, arm, item) for arm in spatial.SYSTEMS]
    assert [r["status"] for r in rows] == [None, "token_exhaustion", None]
    assert all(r["trace"]["calls"] == 1 for r in rows)
    assert rows[1]["output"] == "A simulated reply."
    assert len(mock_model) == 3
    assert all(b["max_tokens"] == 128 and b["stream"] is False for b in mock_model)


def test_errors_stay_in_denominator():
    rows = [{"system": arm, "status": status, "correct": int(status is None), "trace": {"calls": 1}}
            for arm in spatial.SYSTEMS for status in ("api_error", "token_exhaustion", None)]
    for stats in spatial.aggregate(rows).values():
        assert stats["n"] == 3
        assert stats["correct"] == stats["api_error"] == stats["token_exhaustion"] == 1


@pytest.mark.skipif(not (spatial.INSTALL / "livebench/judges/v1/common.py").exists(),
                    reason="Optional upstream LiveBench judge is absent")
def test_pinned_judge_and_report_redaction(tmp_path, monkeypatch):
    import json

    duckdb = pytest.importorskip("duckdb")
    sample = [{"id_sha256": spatial.sha("fake"), "text": "Do not export this prompt."}]
    log = tmp_path / "test.jsonl"
    report = tmp_path / "redacted.json"
    manifest = tmp_path / "manifest.json"
    manifest.write_text("{}")
    monkeypatch.setattr(spatial, "LOG", log)
    monkeypatch.setattr(spatial, "REPORT", report)
    monkeypatch.setattr(spatial, "MANIFEST", manifest)
    monkeypatch.setattr(spatial, "manifest", lambda items: {})
    monkeypatch.setattr(spatial, "sample", lambda: sample)
    monkeypatch.setattr(spatial.sys, "path", list(spatial.sys.path))

    class FakeResult:
        @staticmethod
        def fetchall():
            return [("fake", "simulated-answer")]

    monkeypatch.setattr(duckdb, "execute", lambda *args: FakeResult())
    rows = [
        dict(id_sha256=spatial.sha("fake"), system=arm, input_sha256=spatial.sha(sample[0]["text"]),
             status=status, output="**simulated-answer**", trace={"calls": 1})
        for arm, status in zip(spatial.SYSTEMS, [None, "token_exhaustion", "api_error"])
    ]
    log.write_text("\n".join(map(json.dumps, rows)))
    spatial.score()
    assert "simulated-answer" not in report.read_text()
    assert sample[0]["text"] not in report.read_text()
    assert [r["correct"] for r in json.loads(report.read_text())["paired"]] == [1, 0, 0]

    log.write_text("\n".join(map(json.dumps, rows + [rows[0]])))
    with pytest.raises(RuntimeError, match="duplicate"):
        spatial.score()


def test_posthoc_allows_product_changes_only():
    from benchmarks.v3.livebench_recheck import check_protocol

    frozen = dict(product_sha256="old", code={"judge.py": "123"}, budget=128)
    changed = {**frozen, "product_sha256": "new"}
    check_protocol(frozen, changed)
    with pytest.raises(ValueError):
        check_protocol(frozen, frozen)
    with pytest.raises(ValueError):
        check_protocol(frozen, {**changed, "budget": 256})
    with pytest.raises(ValueError):
        check_protocol(frozen, {**changed, "code": {"judge.py": "abc"}})


def test_posthoc_requires_exactly_the_same_sample():
    from benchmarks.v3.livebench_recheck import validate_rows

    sample = [{"id_sha256": str(index), "text": "a"} for index in range(spatial.COUNT)]
    rows = [dict(id_sha256=q["id_sha256"], input_sha256=spatial.sha("a"), system="v3",
                 trace={"calls": 1}) for q in sample]
    validate_rows(sample, rows)
    with pytest.raises(ValueError):
        validate_rows(sample, rows[:-1] + [rows[0]])
    with pytest.raises(ValueError):
        validate_rows(sample, rows[:-1] + [{**rows[-1], "input_sha256": "other"}])
    with pytest.raises(ValueError):
        validate_rows(sample, rows[:-1] + [{**rows[-1], "trace": {"calls": 2}}])
