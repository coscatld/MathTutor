from datetime import datetime, timezone, timedelta

import pytest

from mathtutor.question_bank.highschool import check_answer, grade, lookup, questions
from mathtutor.question_bank.progress import act
from test_tutor_p0 import client_at

BASE = "/api/v2/math-tutor/desktop/exercise-bank/"


def test_highschool_bank_offline(tmp_path):
    with client_at(tmp_path / "hs.db") as client:
        index = client.get(BASE + "high-school").json()["items"]
        assert all(not ({"reference_answer", "checkpoint_answer", "hints", "explanation"} & set(q)) for q in index)
        q = next(row for row in index if row["id"] == "hs-d01-1")
        url = BASE + "questions/" + q["id"] + "?revision="
        assert client.get(url + "stale").status_code == 409
        url += q["revision"]
        assert client.get(url).json()["text"] == q["text"]
        def submit(action, answer=""):
            response = client.post(url, json={"action": action, "answer": answer})
            assert response.status_code == 200, response.text
            return response.json()

        assert "answer" not in submit("practice")
        assert submit("answer", "1/0")["verdict"] == "unchecked"
        verdict = submit("answer", "12/2")
        assert verdict["progress"]["independent"] and verdict["progress"]["due_at"]
        assert submit("step", "5")["verdict"] == "refuted"
        assert submit("step", "3")["verdict"] == "verified"
        hints = [submit("hint")["hint"] for _ in range(3)]
        assert len(set(hints)) == 3
        assert submit("solution")["answer"] == "6"
        assert submit("answer", "6")["progress"]["independent"]  # first response only
        ref = next(row for row in index if row["scope"] == "reference" and row["hint_count"])
        url = BASE + "questions/" + ref["id"] + "?revision=" + ref["revision"]
        assert client.post(url, json={"action": "answer", "answer": "10"}).status_code == 422
        assert submit("solution")["answer"]


def test_independence_and_delayed_transfer():
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    payload = {"items": {}}
    q = [questions()[f"hs-d01-{i}"] for i in range(1, 6)]
    def attempt(i, day):
        return act(payload, q[i], now+timedelta(days=day), "answer", q[i]["reference_answer"])["progress"]

    act(payload, q[0], now, "hint", "")
    assert not attempt(0, 0)["independent"]
    assert "anchor_at" not in payload
    assert attempt(1, 0)["independent"]
    assert attempt(1, 1)["review_round"] == 0  # same prompt, not a transfer
    assert attempt(2, 1)["review_round"] == 1
    assert attempt(3, 3)["review_round"] == 2
    assert attempt(4, 7)["review_round"] == 3
    assert payload["phase"] == "complete"


@pytest.mark.parametrize("value", ["", "2 1", "0.333333 e0", "2,3", "x=2", "1/0", "2" * 97])
def test_refuse_uncertain_inputs(value):
    assert grade("2", value) == "unchecked"


def test_exact_lookup_and_benchmark_opt_out(monkeypatch):
    stem = questions()["hs-d01-1"]["text"]
    assert lookup(stem) and not lookup(stem + "另一个条件")
    assert check_answer(stem, r"\frac{12}{2}") == "verified"
    monkeypatch.setenv("MATHTUTOR_DISABLE_BANK_LOOKUP", "1")
    assert lookup(stem) is None
    assert check_answer(stem, "6") == "unchecked"
