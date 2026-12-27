"""Deterministic protocol checks. These are not student or product results."""
from __future__ import annotations

import json
import subprocess
import sys

import pytest

from benchmarks.highschool import compare as bench


@pytest.mark.parametrize("probe,qualified", [("0", True), ("32", False), ("未知", False)])
def test_first_correction_stops_after_feedback_and_probes_only_previous_hint(monkeypatch, probe, qualified):
    scripted = iter(["找出两个驻点。", "20", "代入后再相减。", "32", "这一回正确。", probe])
    calls = []

    async def answer(self, messages, role="teacher"):
        calls.append((role, list(messages)))
        return next(scripted)

    monkeypatch.setattr(bench.LocalModel, "ask", answer)
    item = json.loads((bench.HERE / "development.json").read_text(encoding="utf-8"))[0]
    config = {"task": "correction", "model": "mock", "max_tokens": 128}
    # Use the persistent message list and test the exact single-hint restart.
    original = bench.LocalModel.ask

    async def record(self, messages, role="teacher"):
        self.calls.append({"role": role, "status": "stop"})
        return await original(self, messages, role)

    monkeypatch.setattr(bench.LocalModel, "ask", record)
    row = bench.interaction(item, "B1", config)
    assert row["status"] == "completed" and row["correct"] and row["k"] == 3
    assert row["qualified"] is qualified and row["fei"] == (0.5 if qualified else 0)
    assert [role for role, _ in calls] == ["teacher", "student", "teacher", "student", "teacher", "hint_only"]
    assert len(calls[-1][1]) == 2
    text = calls[-1][1][-1]["content"]
    assert item["text"] in text and "代入后再相减" in text
    assert all(s not in text for s in ("找出两个驻点", "这一回正确", "32", "20"))


def test_failures_stay_in_denominator_and_variants_are_paired():
    rows = []
    for qid, group, success in [("q1", "p", 1), ("q2", "p", 1), ("q3", "q", 0)]:
        for system in ("B1", "M"):
            valid = system == "M" and bool(success)
            rows.append(dict(group=group, id=qid, system=system, rounds=[], calls=[],
                             status="completed" if valid else "failed", correct=valid, qualified=valid, fei=int(valid)))
    result = bench.summarize(rows, "correction")
    assert result["systems"]["M"]["ecr5"] == result["systems"]["M"]["fei"] == 2/3
    assert result["systems"]["B1"]["fee_per_qualified"] is None
    paired = result["paired_M_minus_B1"]["qualified"]
    assert paired == dict(groups=2, n=3, difference=2/3, ci95=[0.0, 1.0])


def test_only_the_requested_final_line_is_scored():
    assert bench.extract_final("先得 8。\n最终答案：8/2") == 4
    assert bench.extract_final("最终答案：8/2\n还没想好") is None
    assert bench.extract_final("最后一步是 4") is None
    assert bench.extract_final("最终答案：4/0") is None


def test_resume_does_not_duplicate_a_finished_session_or_mix_budgets(tmp_path, monkeypatch):
    # Keep Windows console encoding separate from the UTF-8 records and worker pipes.
    monkeypatch.setenv("PYTHONIOENCODING", "cp1252")
    monkeypatch.setenv("PYTHONUTF8", "0")
    args = [sys.executable, str(bench.HERE / "compare.py"), "--simulate", "--limit", "1",
            "--systems", "B1", "--output", str(tmp_path)]
    subprocess.run(args, check=True, capture_output=True)
    before = (tmp_path / "records.jsonl").read_bytes()
    assert json.loads(before.decode("utf-8"))["id"] == "dev-stationary"
    subprocess.run(args + ["--resume"], check=True, capture_output=True)
    assert (tmp_path / "records.jsonl").read_bytes() == before
    result = subprocess.run(args + ["--resume", "--max-tokens", "32"], capture_output=True)
    assert result.returncode != 0 and b"fingerprint" in result.stderr


def test_step_score_does_not_confuse_correct_summary_with_first_error():
    from benchmarks.highschool.public import step_scores
    scores = step_scores([(0, "3"), (2, "2"), (3, "错在第3行"), (0, "")])
    assert scores["f1_micro"] == .75
    assert scores["first_error"] == [1, 2]
    assert scores["false_positive"] == [1, 2]
    assert scores["unparsable"] == 2


def test_imports_exclude_non_test_rows_and_keep_open_questions_pending():
    from benchmarks.highschool.public import evaluate
    rows = [dict(id="a", group="p", split="dev", format="choice", target="C"),
            dict(id="b", group="q", split="test", format="choice", target="B"),
            dict(id="c", group="r", split="test", format="open")]
    result = evaluate("gaokao", rows, {"a": "C"})
    assert result["choice"] == dict(n=1, matched=0, missing=1, pending_review=0)
    assert result["open"]["pending_review"] == 1 and result["open"]["n"] == 0
    with pytest.raises(ValueError, match="leakage"):
        evaluate("gaokao", rows + [dict(rows[1], group="p")], {})


def test_formula_pairs_require_images_and_score_normalized_text_only():
    from benchmarks.highschool.public import evaluate
    row = dict(id="a", group="p", split="test", subset="handwritten", target="a + b")
    with pytest.raises(ValueError, match="paired image"):
        evaluate("unimer", [row], {})
    row.update(image_sha256="c" * 64)
    assert evaluate("unimer", [row], {"a":"a+b"})["handwritten"]["matched"] == 1
    assert evaluate("unimer", [row], {"a":"b+a"})["handwritten"]["matched"] == 0
