"""Offline scoring checks do not require external data, network or a model."""
import pytest

from benchmarks.v3.controls import controls
from benchmarks.v3.dialogues import items
from benchmarks.v3.followup import fresh
from benchmarks.v3.freeze import prompt
from benchmarks.v3.score import metric, paired
from mathtutor.application.v3_pedagogy import first_error_reply, numeric_feedback


def test_prompt_is_invariant_to_key_and_rationale():
    public = dict(question="2+3=?",choices=["2","3","4","5"])
    assert prompt(public) == prompt(dict(public, answer="A", explanation="secret", family="abc"))
    assert prompt(public).count("\n")==5


def test_pairing_and_denominators():
    result = paired([("group-a",True,False), ("group-a",False,True), ("group-b",True,True)])
    assert result["n"] == 3 and result["groups"] == 2
    assert result["ci95_pp"] == [0.0,0.0]
    assert result["wins"] == result["losses"] == 1
    rows = [dict(task="steps",calls=1,ok=ok,negative=negative,valid=valid,positive=positive)
            for ok,negative,valid,positive in [(False,True,False,False),(False,True,True,True),
                                               (True,False,True,True),(False,False,True,False)]]
    out = metric(rows)
    assert out["accuracy"] == .25
    assert out["false_positive"] == out["invalid_on_clean"] == out["exact_line"] == 1


@pytest.mark.parametrize("source", [items,fresh])
def test_all_numeric_problems_have_one_verified_answer_and_an_incorrect_start(source):
    cases = list(source())
    assert len(cases) == 18
    assert not {q["text"] for q in items()}.intersection(q["text"] for q in fresh())
    for q in cases:
        book = {"display_text": q["text"]}
        assert "不一致" in numeric_feedback(book, q["initial"], "check")
        assert "核对一致" in numeric_feedback(book, q["answer"], "check")


def test_balanced_controls():
    examples, gold = controls()
    assert len(examples) == len(gold) == 180
    assert len({x["group"] for x in examples}) == 90
    assert [list(gold.values()).count(str(n)) for n in range(3)] == [90,45,45]
    assert all(first_error_reply(x["text"]) == gold[x["id"]] for x in examples)


def test_short_reasoning_format_and_prefix():
    from benchmarks.v3.reason import letter, prefix
    assert letter("先计算。\n答案：D") == "D"
    assert letter(r"答案：$\boxed{C}$") == "C"
    assert not letter("答案：A 或 B")
    assert not letter("答案：A\n但是")
    assert prefix([[1,2,3,4],[1,2,7,4]]) == 2
    assert prefix([[1,2],[1,2,3]]) == 1


def test_only_relax_the_missing_line_break():
    from benchmarks.v3.format_audit import final_choice
    assert final_choice("计算结果为 3。答案：B") == "B"
    assert final_choice("计算结果为 3。\n答案：B") == "B"
    assert not final_choice("答案：A，或许答案：B")
    assert not final_choice("尝试 A 或 B")
    assert not final_choice("答案：A/B")


def test_full_trial_has_one_completion_and_a_separate_tool_result():
    from benchmarks.highschool.compare import digest
    from benchmarks.v3.full_score import BUDGET, compact, messages
    from benchmarks.v3.reason import DIRECT
    task = dict(id="math", task="calculus", group="test", text="求导\n" + DIRECT)
    solver = dict(input_hash=digest(task["text"]), calls=[], response="D", status="COMPLETED")
    response = dict(tokens=12, raw="先代入。答案：B", capped=False, message_sha=digest(messages(task)))
    row = compact(task, response, solver)
    assert (row["strict"], row["explicit"], row["tool"]) == ("", "B", "D")
    capped = compact(task, dict(response, tokens=BUDGET, capped=True), solver)
    assert (capped["strict"], capped["explicit"], capped["tool"]) == ("", "", "D")
    assert messages(task) == messages(dict(task, answer="D", explanation="private"))
    with pytest.raises(AssertionError):
        compact(task, dict(response, message_sha="mismatch"), solver)
    with pytest.raises(AssertionError):
        compact(task, response, dict(solver, input_hash="mismatch"))
