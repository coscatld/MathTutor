"""The same student routes are exercised for direct, button, and restored turns."""
from __future__ import annotations

import json

import pytest

from mathtutor.api.product_state import get_product_state
from test_tutor_p0 import client_at, count, send, summary

WS = "/api/v2/math-tutor/ws"
EXTREMA = "讨论 f(x)=x³−3ax 的极值点个数，a 是实数"
CUBE = "正方体 ABCD-A₁B₁C₁D₁ 的棱长为 2，求直线 AC₁ 与平面 ABCD 所成角。为什么不能直接看图量角？"


def complete(frames):
    assert not any(f["event_type"] in {"turn_error", "assistant_error"} for f in frames), frames
    return next(f for f in frames if f["event_type"] == "assistant_complete")


@pytest.mark.parametrize("question", [CUBE, EXTREMA])
@pytest.mark.parametrize("command,payload", [("request_solution", {}), ("send_message", {"text": "完整解答"})])
def test_high_school_walkthrough_and_restoration(tmp_path, question, command, payload):
    db = tmp_path / "discussion.db"
    with client_at(db) as client, client.websocket_connect(WS) as ws:
        turn = complete(send(ws, "send_message", "start", {"text": question}))
        original = turn["problem_context"]
        assert original["display_text"] == question
        assert original["help_mode"] == "explore" and not original["solution_seen"]
        assert "request_solution" in summary(client)["allowed_next_inputs"]
        tip = complete(send(ws, "request_hint", "tip"))
        assert tip["problem_context"]["help_mode"] == "hint"
        assert not tip["problem_context"]["solution_seen"]
        assert "1/√3" not in tip["payload"]["final_text"] and "极大值点" not in tip["payload"]["final_text"]
    with client_at(db) as client, client.websocket_connect(WS) as ws:
        full = complete(send(ws, command, "full", payload))
        assert full["problem_context"]["problem_id"] == original["problem_id"]
        assert full["problem_context"]["solution_seen"]
        assert "尚无可核验" not in full["payload"]["final_text"]
        assert ("向量" if question == CUBE else "极大") in full["payload"]["final_text"]
        assert count(db, "learning_events") == count(db, "attempt_assessments") == 0


def test_submitted_work_gets_the_same_safe_projection_on_restore(tmp_path):
    db = tmp_path / "steps.db"
    with client_at(db) as client, client.websocket_connect(WS) as ws:
        send(ws, "send_message", "start", {"text": "2x+3=7"})
        raw = "2x=10\n\nx=2"
        bad = complete(send(ws, "submit_attempt", "one", {"answer": raw}))
        feedback = bad["problem_context"]["working_feedback"]
        assert feedback["text"] == raw and feedback["revision"] == 1
        assert [(l["line"], l["previous_line"], l["status"]) for l in feedback["lines"]] == [
            (1, 0, "refuted"), (3, 1, "verified_final")]
        assert all(set(row) == {"line", "previous_line", "status", "hint"} for row in feedback["lines"])
        assert "verified_claims" not in json.dumps(feedback)
        assert "末行" in bad["payload"]["final_text"]
        assert summary(client)["problem_context"]["working_feedback"] == feedback
    with client_at(db) as client, client.websocket_connect(WS) as ws:
        assert summary(client)["problem_context"]["working_feedback"] == feedback
        unknown = complete(send(ws, "submit_attempt", "two", {"answer": "2x=4\n这一步不会\nx=2"}))
        revision = unknown["problem_context"]["working_feedback"]
        assert [l["status"] for l in revision["lines"]] == ["verified", "unchecked", "verified_final"]
        assert revision["lines"][1]["hint"] == "本行暂时无法核验"
        assert revision["revision"] == 2
        send(ws, "submit_attempt", "three", {"answer": "2x=4\nx=2"})
        fixed = summary(client)["problem_context"]["working_feedback"]
        assert fixed["revision"] == 3 and all(l["status"] == "verified" for l in fixed["lines"])
        assert count(db, "attempt_submissions") == 3


def test_discussion_does_not_reuse_refuted_steps_or_disclose_a_hint_answer(tmp_path):
    class Teacher:
        def __init__(self):
            self.contexts = []

        async def respond(self, text, **kwargs):
            self.contexts.append(json.loads(kwargs["problem_context"]))
            if len(self.contexts) < 3:
                return "先算 $3+4=8$。"
            return "最终答案是 99。"

    with client_at(tmp_path / "proof.db") as client, client.websocket_connect(WS) as ws:
        teacher = Teacher()
        get_product_state().controller.chat_responder = teacher
        first = complete(send(ws, "send_message", "start", {"text": "求积分 ∫x³sin(x)dx"}))
        assert "未通过" in first["payload"]["final_text"]
        tip = complete(send(ws, "request_hint", "help"))
        assert "3+4=8" not in json.dumps(teacher.contexts[-1])
        assert "99" not in tip["payload"]["final_text"]


def test_misconception_is_reversible_and_switches_do_not_carry_help(tmp_path):
    db = tmp_path / "prior.db"
    with client_at(db) as client, client.websocket_connect(WS) as ws:
        start = complete(send(ws, "send_message", "intro", {"text": EXTREMA}))
        bad = complete(send(ws, "send_message", "mistake", {"text": "检查我的步骤\na=0 时 f′(0)=0，所以 0 是极值点"}))
        assert "驻点" in bad["payload"]["final_text"] and "左右" in bad["payload"]["final_text"]
        assert bad["problem_context"]["help_mode"] == "check"
        assert "变号" in bad["problem_context"]["diagnostic_probe"]
        assert bad["problem_context"]["problem_id"] == start["problem_context"]["problem_id"]
        retry = complete(send(ws, "send_message", "retry", {"text": "a=0 时左右不变号，所以没有极值"}))
        assert not retry["problem_context"]["diagnostic_probe"]
        graph = complete(send(ws, "send_message", "draw", {"text": "画图探索"}))
        assert graph["problem_context"]["help_mode"] == "explore"
        complete(send(ws, "request_solution", "full"))
        next_item = complete(send(ws, "send_message", "new", {"text": "新题：" + CUBE}))
        assert next_item["problem_context"]["display_text"] == CUBE
        assert not next_item["problem_context"]["solution_seen"]
        assert next_item["problem_context"]["problem_id"] != start["problem_context"]["problem_id"]
        assert count(db, "learning_events") == 0


def test_worksheet_explanations_and_rechecks_do_not_duplicate_grades(tmp_path):
    db = tmp_path / "review.db"
    with client_at(db) as client, client.websocket_connect(WS) as ws:
        send(ws, "send_message", "start", {"text": "2x+3=7"})
        send(ws, "submit_attempt", "complete", {"answer": "2x=4\nx=2"})
        assert "submit_attempt" in summary(client)["allowed_next_inputs"]
        before = count(db, "attempt_assessments")
        explanation = complete(send(ws, "send_message", "why", {"text": "第 1 行「2x=4」为什么？"}))
        assert "原题" in explanation["payload"]["final_text"]
        bad = complete(send(ws, "submit_attempt", "edit", {"answer": "2x=10\nx=2"}))
        assert bad["problem_context"]["working_feedback"]["lines"][0]["status"] == "refuted"
        assert "不重复计分" in bad["payload"]["final_text"]
        assert count(db, "attempt_assessments") == before


async def test_claim_receipts_keep_per_formula_scope_failures_and_budget():
    from mathtutor.application.math_claims import MAX_CLAIMS, certify
    from mathtutor.application.verification_backend import InProcessVerificationBackend, VerificationTimeoutError

    class Timeout:
        async def verify(self, *args):
            raise VerificationTimeoutError("unavailable")

    result = await certify("$2+3=5$。", Timeout())
    assert result.counts() == {"verified": 0, "refuted": 0, "unchecked": 1}
    assert result.claims[0]["basis"] == "verification_unavailable"
    backend = InProcessVerificationBackend()
    chain = await certify("$2x=4$。所以 $x=2$。", backend)
    assert [c["status"] for c in chain.claims] == ["unchecked", "verified"]
    assert chain.claims[1]["depends_on"] == [1] and chain.claims[1]["scope"] == "2x=4"
    over = await certify("$3+4=7$。" * MAX_CLAIMS + "$8+8=88$。", backend)
    assert over.skipped == over.unchecked == 1 and over.verified == MAX_CLAIMS
    long = await certify("$" + "=".join(["3"] * (MAX_CLAIMS + 3)) + "$。", backend)
    assert long.skipped == long.unchecked == MAX_CLAIMS + 2 and not long.verified


@pytest.mark.parametrize("expr", ["f′(3)=6", "f'(4)=8", "g″(1)=5", r"f^\prime(4)=8",
                                  r"f^{\prime}(3)=6", r"f^{\prime}\left(4\right)=8", r"f^{\prime\prime}(4)=8"])
@pytest.mark.parametrize("wrap", ["{}", "${}$", r"\({}\)"])
async def test_derivative_values_are_not_arithmetic_fragments(expr, wrap):
    from mathtutor.application.math_claims import certify, extract_statements
    from mathtutor.application.verification_backend import InProcessVerificationBackend

    text = wrap.format(expr) + "，3+4=8。"
    assert [s.shown for s in extract_statements(text)] == [expr, "3+4=8"]
    result = await certify(text, InProcessVerificationBackend())
    assert result.counts() == {"unchecked": 1, "verified": 0, "refuted": 1}
    assert result.refuted[0][0].shown == "3+4=8"


def test_hint_does_not_credit_fabricated_student_work():
    from mathtutor.application.discussion_notebook import safe_hint

    step = "求导后找临界点。"
    assert safe_hint(step + "你已经求出导数，接下来代入两个临界点。") == step
    assert "你已经" not in safe_hint("你已经证明该结论。")
    # The simulated student supplied a number, without any derivative.
    response = "你已经正确求导并找到了临界点，但计算极值时可能出错了。请检查极值的计算步骤。"
    assert "请先写出导数" in safe_hint(response)
    assert safe_hint("如果你已经求出导数，请判断它的符号。") == "如果你已经求出导数，请判断它的符号。"


@pytest.mark.parametrize("question,fragment", [
    ("如图，求图中标记的角。", "补充"),
    ("因为直线垂直于平面内一条直线，所以它垂直于平面，对吗？", "相交"),
    ("已知球半径如何求体积？", "半径"),
])
def test_geometry_question_without_algebra_is_not_a_greeting(tmp_path, question, fragment):
    with client_at(tmp_path / "missing.db") as client, client.websocket_connect(WS) as ws:
        result = complete(send(ws, "send_message", "intro", {"text": question}))
        assert result["problem_context"]["display_text"] == question
        assert fragment in result["payload"]["final_text"]
        assert summary(client)["evidence_summary"]["independent"] == 0


@pytest.mark.parametrize("question,action", [
    ("2x+3=7，请给我完整解答", "SHOW_SOLUTION"), ("请给出完整解答：2x+3=7", "SHOW_SOLUTION"),
    ("只给我一个提示，2x+3=7", "GIVE_HINT"),
])
def test_first_turn_explicit_request_opens_only_the_expected_scope(tmp_path, question, action):
    with client_at(tmp_path / "explicit.db") as client, client.websocket_connect(WS) as ws:
        frames = send(ws, "send_message", "start", {"text": question})
        end = complete(frames)
        assert action in [f["payload"].get("action") for f in frames]
        if action == "GIVE_HINT":
            assert "SHOW_SOLUTION" not in str(frames)
        assert end["problem_context"]["lifecycle"] != "discussion"


@pytest.mark.parametrize("acknowledge", [True, False])
def test_located_feedback_only_affects_the_following_attempt(tmp_path, acknowledge):
    from contextlib import closing
    import sqlite3

    db = tmp_path / "feedback.db"
    with client_at(db) as client, client.websocket_connect(WS) as ws:
        send(ws, "submit_problem", "p", {"text": "2x+3=7"})
        bad = complete(send(ws, "submit_attempt", "miss", {"answer": "2x=10\nx=2"}))
        assert bad["delivery_id"].startswith("worksheet_feedback:")
        if acknowledge:
            ws.send_json({"type": "delivery_presented", "delivery_id": bad["delivery_id"]})
        result = complete(send(ws, "submit_attempt", "repair", {"answer": "2x=4\nx=2"}))
        state = summary(client)
        assert state["active_offer"]["purpose"] == "A2"
        assert "订正后" in result["payload"]["final_text"]
        assert "已经独立完成" not in result["payload"]["final_text"]
    with closing(sqlite3.connect(db)) as conn:
        attempts = [json.loads(r[0]) for r in conn.execute(
            "SELECT payload FROM learning_events WHERE event_type='attempt_assessed' ORDER BY event_seq")]
        assert [a["evidence_kind"] for a in attempts] == ["independent", "assisted" if acknowledge else "unknown"]
        assert attempts[1]["prior_task_attempt"] and attempts[1]["prior_help_event_ids"]
        levels = conn.execute("SELECT correctness, effective_assistance_level FROM mastery_evidence ORDER BY rowid").fetchall()
        assert levels == [("incorrect", 0), ("correct", 1)]
