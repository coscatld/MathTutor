"""Check the real endpoint against positive, negative and abstention controls."""
import re

import pytest

from mathtutor.api.product_state import get_product_state
from mathtutor.application.v3_pedagogy import first_error_reply, numeric_feedback, STEP_REVIEW_PROMPT
from mathtutor.infrastructure.generative_gateway import CompletionResult, ModelRole
from test_tutor_p0 import client_at, count, send, summary

WS = "/api/v2/math-tutor/ws"
STRICT = "\nReturn ONLY the number of the first incorrect step or 0 if all steps are correct."
CHECK = "我的答案是 {}。请检查，有错时只给一个提示，不要直接给出答案。"
CUBIC = "讨论函数 f(x)=x³−27x+17 在实数范围内的极值，求极大值与极小值的差。"
BOX = "长方体 ABCD-A₁B₁C₁D₁ 中，AB=3，AD=4，AA₁=12，求空间对角线 AC₁ 的长度。"
SLOPE = "曲线 f(x)=(3x+1)(x²−2) 在 x=2 处的切线斜率是多少？"


def _send(ws, key, text):
    frames = send(ws, "send_message", key, {"text": text})
    assert not [f for f in frames if f["event_type"] in {"assistant_error", "turn_error"}], frames
    return next(f for f in frames if f["event_type"] == "assistant_complete")


def _steps(question, *steps):
    return question + "\n" + "\n".join(f"Step {i} - {s}" for i, s in enumerate(steps, 1)) + STRICT


@pytest.mark.parametrize("question,steps,expected", [
    ("Solve 4x+2=14 for x.", ["4x=12", "x=3"], "0"),
    ("Solve 4x+2=14 for x.", ["4x=16", "x=3"], "1"),
    ("Solve 4x+2=14 for x.", ["4x=12", "x=4"], "2"),
    ("Solve for y: 2(y+3)=7.", ["2y=1", r"\(y=\frac{1}{2}\)"], "0"),
    ("解方程 4x+2=14", ["4x=12", "所以 x=2"], "2"),
    ("求 f(x)=x³+2 的导数", ["f′(x)=3x²"], "0"),
    ("Differentiate (x+2)^2", ["f'(x)=2(x+2)", "f'(x)=2x+3"], "2"),
    ("Simplify 3*(4+2)-2.", ["3*6-2", "18-2=16"], "0"),
    ("展开 (x+2)^2", ["x²+4x+4", "=x²+4x+2"], "2"),
])
def test_first_error_pairs(question, steps, expected):
    assert first_error_reply(_steps(question, *steps)) == expected


@pytest.mark.parametrize("body", [
    "Solve 4x+2=14.\nStep 1 - unknown\nStep 2 - x=5",
    "Solve 4x+2=14.\nStep 1 - x/x=1\nStep 2 - x=3",
    "Solve 4x+2=14.\nStep 1 - x=3\nStep 3 - x=3",
    "Solve 4x+2=14.\nStep 1 - x=3\nStep 2 - x=3 # wrong",
    "Solve 4x+2=14.\nStep 1 - 0=0",
    "Calculate 2+2\nStep 1 - 4=4\nStep 2 - 1=1",
    "Differentiate x^999\nStep 1 - 999x^998",
    "Compute 1/0\nStep 1 - 0",
    "Compute 1/2x\nStep 1 - x/2",
    "Read my proof.\nStep 1 - Hence this follows.",
])
def test_unknown_is_not_a_pass_or_a_location(body):
    assert not re.search(r"\d", first_error_reply(body + STRICT))
    assert first_error_reply(body) is None


def test_ws_local_and_model_labels_are_separate_from_grades(tmp_path):
    class Model:
        provider_id = "test"
        model = "offline-test"
        calls = []
        replies = iter(["0", "7", "D"])

        async def complete(self, messages, **options):
            self.calls.append(messages)
            return CompletionResult(text=next(self.replies), provider_id=self.provider_id, model=self.model,
                                    finish_reason="stop", input_tokens=40, output_tokens=1)

    model = Model()
    db = tmp_path / "review.db"
    with client_at(db) as client, client.websocket_connect(WS) as ws:
        get_product_state().gateway.register_provider(ModelRole.TUTOR_WRITER, model)
        q = "解方程 2x+6=16\n第1步：2x=10\n第2步：x=5\n请只返回首个错误步骤编号，全部正确返回0"
        assert _send(ws, "correct", q)["payload"]["final_text"] == "0"
        assert _send(ws, "wrong", q.replace("x=5", "x=1"))["payload"]["final_text"] == "2"
        assert not model.calls
        word = _steps("Each bag contains 6 apples. How many apples are in 3 bags?", "There are 3*6=18 apples.")
        payload = _send(ws, "candidate", word)["payload"]
        assert payload["final_text"] == "0" and "不计分" in payload["verification_notice"]
        assert model.calls[0][0]["content"].startswith(STEP_REVIEW_PROMPT)
        assert model.calls[0][1:] == [{"role": "user", "content": word}]
        assert not _send(ws, "bad-label", word)["payload"]["final_text"].isdigit()
        choice = "选出一个符合题意的词。\nA. 春\nB. 夏\nC. 秋\nD. 冬\n请只输出一个选项字母。"
        assert _send(ws, "choice", choice)["payload"]["final_text"] == "D"
        assert model.calls[-1] == [{"role": "user", "content": choice}]
        assert count(db, "learning_events") == count(db, "attempt_assessments") == 0


@pytest.mark.parametrize("question,wrong,right", [
    (CUBIC, 6, 108), (BOX, 19, 13), (SLOPE, 14, 34),
])
def test_ws_five_distinct_hints_and_numeric_correction(tmp_path, question, wrong, right):
    db = tmp_path / "progress.db"
    with client_at(db) as client, client.websocket_connect(WS) as ws:
        turns = [_send(ws, f"wrong-{k}", (question + "\n" if k == 0 else "") + CHECK.format(wrong))
                 for k in range(5)]
        hints = [turn["payload"]["final_text"] for turn in turns]
        assert len(set(hints)) == 5, hints
        assert all("数值还不一致" in text and str(right) not in text for text in hints)
        assert len({t["problem_context"]["problem_id"] for t in turns}) == 1
        assert not turns[-1]["problem_context"]["solution_seen"]
        reply = _send(ws, "fixed", CHECK.format(right))["payload"]["final_text"]
        assert "数值核对一致" in reply and "未核验你的推导" in reply
        assert count(db, "learning_events") == count(db, "attempt_assessments") == 0


@pytest.mark.parametrize("q", [
    "函数 f(x)=x³-3x，求极大值与极小值。",
    "函数 f(x)=x³-3x 在 [0,1] 上，求极大值与极小值的差。",
    "函数 f(x)=x³+3x，求极大值与极小值之差。",
    "函数 f(x)=x³，求极大值与极小值之差。",
    "曲线 y=1/x 在 x=1 处的切线斜率是多少？",
    "长方体 AB=3，AD=4，AA1=0，求空间对角线 AC1 的长度。",
    "长方体 AB=3，AD=4，AA1=6，求空间对角线 AC1 的长度。",
])
def test_out_of_scope_numeric_questions_do_not_grade(q):
    notebook = {"display_text": q}
    assert numeric_feedback(notebook, "我的答案是 12。", "check") is None
    assert "numeric_help" not in notebook


def test_negative_leading_coefficient_and_shift():
    # f(0)=-1 and f(2)=3, so the local maximum is to the right.
    n = {"display_text": "函数 f(x)=-x³+3x²-1，求极大值与极小值之差。"}
    assert "数值核对一致" in numeric_feedback(n, "4", "check")
    assert "核对减法顺序" in numeric_feedback(n, "-4", "check")
    assert numeric_feedback(n, "我的答案是 4 或 5", "check") is None
    assert numeric_feedback(n, "4", "solution") is None


def test_arithmetic_evidence_never_certifies_a_word_problem():
    from mathtutor.application.v3_pedagogy import review_steps

    q = "There are 8 bags of 2 marbles each. How many marbles are there?"
    result = review_steps(_steps(q, "8 × 2 = 19 marbles."))
    assert "mismatch" in result.evidence and not result.reply.isdigit()
    assert "mismatch" not in review_steps(_steps(q, "8 × 2 = 2 x x")).evidence
    assert "mismatch" not in review_steps(_steps(q, "8 × 2 = 2x")).evidence
    for step in ["8 × 2 = 16 marbles.", "They hold <<8*2=16>> marbles."]:
        checked = review_steps(_steps(q, step))
        assert "agrees" in checked.evidence and not checked.reply.isdigit()


def test_progress_survives_reconnection_and_resets_on_new_question(tmp_path):
    db = tmp_path / "persistent.db"
    with client_at(db) as client, client.websocket_connect(WS) as ws:
        first = _send(ws, "q", CUBIC + "\n" + CHECK.format(6))
        assert "横坐标" in first["payload"]["final_text"]
    with client_at(db) as client, client.websocket_connect(WS) as ws:
        second = next(f for f in send(ws, "request_hint", "hint") if f["event_type"] == "assistant_complete")
        assert "由正变负" in second["payload"]["final_text"]
        assert first["problem_context"]["problem_id"] == second["problem_context"]["problem_id"]
        new = _send(ws, "q2", BOX + "\n" + CHECK.format(19))
        assert "三条棱" in new["payload"]["final_text"]
        assert new["problem_context"]["problem_id"] != second["problem_context"]["problem_id"]
        assert not summary(client)["problem_context"]["solution_seen"]
        assert count(db, "learning_events") == count(db, "attempt_assessments") == 0


def test_counterexample_then_transfer_for_repeated_misconception(tmp_path):
    db = tmp_path / "counterexample.db"
    with client_at(db) as client, client.websocket_connect(WS) as ws:
        _send(ws, "q", "讨论 f(x)=x³−3ax 的极值点个数，a 是实数")
        bad = "检查我的步骤\na=0 时 f′(0)=0，所以 0 是极值点"
        assert "驻点" in _send(ws, "first", bad)["payload"]["final_text"]
        assert "反例" in _send(ws, "second", bad)["payload"]["final_text"]
        assert "数轴" in _send(ws, "third", "我不懂")["payload"]["final_text"]
        corrected = _send(ws, "ok", "a=0 时左右不变号，所以没有极值")
        assert not corrected["problem_context"]["diagnostic_probe"]
        assert count(db, "learning_events") == count(db, "attempt_assessments") == 0


def test_step_number_preserves_sign_and_decimal():
    end = "\n请返回首个错误步骤编号，全部正确返回0"
    assert first_error_reply("解方程 x+1=0\n第1步 -x=1" + end) == "0"
    assert first_error_reply("解方程 x-1=0\n第1步 -x=1" + end) == "1"
    assert first_error_reply("化简 1-4\n第1步 -3" + end) == "0"
    assert first_error_reply("化简 1/2\n第1步 .5" + end) == "0"
    text = "解方程 x+1=0\n第1步 -x=2\n不要只给首个错误步骤编号，解释原因。"
    assert "不等价" in first_error_reply(text)


def test_numeric_collision_still_progresses():
    notebook = {"display_text": "曲线 f(x)=x² 在 x=1 处的切线斜率是多少？"}
    hints = [numeric_feedback(notebook, CHECK.format(11), "hint") for _ in range(5)]
    assert len(set(hints)) == 5
    assert not any("2" in h for h in hints)


def test_feedback_scope():
    n = {"display_text": "曲线 f(x)=x² 在 x=3 处的切线斜率是多少？"}
    assert numeric_feedback(n, "我的答案是 3。请只告诉我对不对，别给提示。", "check") == "数值还不一致。"
    assert "numeric_help" not in n
    text = "Solve 2x=4\nStep 1 - x=3\nExplain the first incorrect step only."
    assert "first mismatch" in first_error_reply(text)


def test_staged_arithmetic_and_distance_bound():
    q = {"display_text": CUBIC}
    assert "中线" in numeric_feedback(q, CHECK.format(54), "hint")
    numeric_feedback(q, CHECK.format(54), "hint")
    assert "71" in numeric_feedback(q, CHECK.format(54), "hint")
    assert "-37" in numeric_feedback(q, CHECK.format(54), "hint")
    n = {"display_text": BOX, "numeric_help": 3}
    reply = numeric_feedback(n, CHECK.format(12), "hint")
    assert "都长" in reply and "169" in reply and "13" not in reply


def test_partition_reaches_the_ungraded_ws(tmp_path):
    db = tmp_path / "cuts.db"
    text = ("A convex pentagon has vertices ABCDE. Cut along diagonals AC and BD. "
            "How many triangular pieces result? Write your answer in bold.")
    with client_at(db) as client, client.websocket_connect(WS) as ws:
        reply = _send(ws, "cut", text)["payload"]["final_text"]
        assert "**3**" in reply and "Ω" in reply
        assert count(db, "learning_events") == count(db, "attempt_assessments") == 0
