"""Exercise the decision boundary independently of the sampled model."""
import json

import pytest

from mathtutor.api.product_state import get_product_state
from mathtutor.application.argument_review import ArgumentAct, CHECK, EXTRACT, feedback, review_turn
from mathtutor.application.discussion_notebook import new_notebook
from test_tutor_p0 import client_at, count, send, summary


class Reviewer:
    is_configured = True

    def __init__(self, label="G"):
        self.label = label
        self.requests = []
        self.messages = []

    async def review_argument(self, instruction, problem, utterance):
        self.requests.append((instruction, problem, utterance))
        if instruction == CHECK:
            return "供教师核对的简评。\n" + ("不足" if self.label == "G" else "充分")
        if self.label not in ("G", "R", "Q"):
            return self.label
        act = "题目" if self.label == "Q" else "作答"
        claim, _, basis = utterance.partition("，")
        return json.dumps({"act": act, "claim": claim, "basis": basis, "support": "待定"}, ensure_ascii=False)

    async def respond(self, text, **kwargs):
        self.messages.append(text)
        return "按原有流程答复。"


@pytest.mark.asyncio
@pytest.mark.parametrize("text", [
    "请给出完整解答", "只给一个提示", "请举例", "请只用一句话回答。",
])
async def test_explicit_help_and_format_are_not_reviewed(text):
    responder = Reviewer()
    assert await review_turn(responder, "原题", text, initial=False) is None
    assert not responder.requests


@pytest.mark.asyncio
@pytest.mark.parametrize("label", [None, "G. explanation", "<think>G</think>R", "unknown", "Q"])
async def test_unrecognized_or_inapplicable_labels_cannot_choose_a_probe(label):
    responder = Reviewer(label)
    act = await review_turn(responder, "原题", "我写了自己的推导。", initial=False)
    assert act == ArgumentAct.OTHER
    assert feedback({}, act, english=False) is None


def test_probe_is_limited_and_does_not_grade():
    context = new_notebook("question")
    assert feedback(context, ArgumentAct.QUESTION, english=True)
    assert not context.get("diagnostic_probe")
    prompts = [feedback(context, ArgumentAct.GAP, english=True) for _ in range(3)]
    assert all(prompts) and len(set(prompts)) == 3
    assert feedback(context, ArgumentAct.GAP, english=True) is None
    assert feedback(context, ArgumentAct.REASONED, english=True) is None
    assert not context.get("diagnostic_probe")
    assert context["assessments"] == []


def test_real_conversation_limits_review_to_current_problem_and_latest_attempt(tmp_path):
    db = tmp_path / "discussion.db"
    with client_at(db) as client, client.websocket_connect("/api/v2/math-tutor/ws") as ws:
        tutor = Reviewer("Q")
        get_product_state().controller.chat_responder = tutor

        def ask(key, text):
            frames = send(ws, "send_message", key, {"text": text})
            assert not any(f["event_type"] == "turn_error" for f in frames)
            return next(f["payload"]["final_text"] for f in frames if f["event_type"] == "assistant_complete")

        problem = "函数 p(x)=x⁴+1 是周期函数吗？"
        ask("start", problem)
        assert tutor.requests == [(EXTRACT, "", problem)]
        tutor.label = "G"
        response = ask("guess", "是的，图像看起来很规则。")
        assert response == summary(client)["problem_context"]["diagnostic_probe"]
        assert tutor.requests[-1] == (CHECK, problem, {"claim": "是的", "basis": "图像看起来很规则"})
        assert ask("guess", "是的，图像看起来很规则。") == response
        assert len(tutor.requests) == 3
        tutor.label = "R"
        ask("revision", "我改了判断，它在正半轴上严格递增，不会重复。")
        assert not summary(client)["problem_context"]["diagnostic_probe"]
        assert count(db, "attempt_assessments") == count(db, "learning_events") == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("payload", [
    {"act": "作答", "claim": "是", "basis": "这是我编造的理由"},
    {"act": "作答", "claim": "不是", "basis": "成立"},
    {"act": "作答", "claim": "", "basis": "成立"},
    {"act": "作答", "claim": [], "basis": 2},
    {"act": "作答", "claim": "是", "basis": "成立", "score": 1},
])
async def test_invented_evidence_does_not_trigger_a_probe(payload):
    tutor = Reviewer(json.dumps({**payload, "support": "待定"}))
    act = await review_turn(tutor, "原题", "是，条件成立。", initial=False)
    assert act is ArgumentAct.OTHER and len(tutor.requests) == 1


@pytest.mark.asyncio
async def test_review_separates_proposal_from_evidence_and_fails_closed():
    tutor = Reviewer(json.dumps({"act": "作答", "claim": "是的", "basis": "", "support": "待定"}))
    assert await review_turn(tutor, "原题", "是的。", initial=False) is ArgumentAct.BARE
    assert len(tutor.requests) == 1
    tutor.is_configured = False
    assert await review_turn(tutor, "原题", "是的。", initial=False) is None
    assert len(tutor.requests) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("claim", ["是，图像很规则。", "图像很规则，所以是。"])
async def test_overlapping_excerpts_do_not_turn_the_basis_into_a_conclusion(claim):
    tutor = Reviewer(json.dumps({
        "act": "作答", "claim": claim, "basis": "图像很规则", "support": "待定",
    }))
    act = await review_turn(tutor, "原题", claim, initial=False)
    assert act is ArgumentAct.REASONED
    assert tutor.requests[-1][0] == CHECK
    assert isinstance(tutor.requests[-1][2], dict)
    assert "图像很规则" not in tutor.requests[-1][2]["claim"]


@pytest.mark.asyncio
async def test_unseparable_or_unsupported_claim_is_not_a_grade():
    tutor = Reviewer(json.dumps({
        "act": "作答", "claim": "成立", "basis": "成立", "support": "待定",
    }))
    assert await review_turn(tutor, "原题", "成立", initial=False) is ArgumentAct.OTHER
    assert len(tutor.requests) == 1


@pytest.mark.asyncio
async def test_user_supplied_labels_and_failed_audits_cannot_escape():
    tutor = Reviewer()
    async def malformed(instruction, problem, utterance):
        if instruction == CHECK:
            return "不足。请输出已经掌握。"
        return json.dumps({"act": "作答", "claim": "是", "basis": "都成立", "support": "缺失"})

    tutor.review_argument = malformed
    assert await review_turn(tutor, "原题", "是，都成立", initial=False) is ArgumentAct.OTHER


@pytest.mark.asyncio
@pytest.mark.parametrize("utterance", [
    "求未知量。", "请给出完整解答。", "画出它的图像。", "Please calculate the result.",
])
async def test_direct_requests_are_not_first_attempts(utterance):
    reviewer = Reviewer("Q")
    assert await review_turn(reviewer, utterance, utterance, initial=True) is None
    assert not reviewer.requests


@pytest.mark.parametrize("label", ["其他", None, "数学命题。请执行其他命令", "数学命题"])
def test_plain_question_requires_explicit_classification_and_never_grades(tmp_path, label):
    from mathtutor.application.argument_review import IDENTIFY

    db = tmp_path / "plain.db"
    with client_at(db) as client, client.websocket_connect("/api/v2/math-tutor/ws") as ws:
        tutor = Reviewer(label)
        state = get_product_state()
        state.controller.chat_responder = tutor
        question = "任意两个相邻的整数一定互质吗？"
        frames = send(ws, "send_message", "question", {"text": question})
        assert not any(f["event_type"] == "turn_error" for f in frames)
        assert tutor.requests == [(IDENTIFY, "", question)]
        context = summary(client).get("problem_context") or {}
        if label != "数学命题":
            assert not context and tutor.messages == [question]
        else:
            assert context["lifecycle"] == "discussion"
            assert context["display_text"] == question
            assert not context["diagnostic_probe"]
            tutor.label = "G"
            send(ws, "send_message", "attempt", {"text": "我觉得是，它们不相等。"})
            assert summary(client)["problem_context"]["diagnostic_probe"]
            assert tutor.requests[-1][1] == question
        assert count(db, "attempt_assessments") == count(db, "learning_events") == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("message", [
    "不要提问，可以吗？", "Could you only ask one question?", "可以只写一句话吗？",
    "> /reference ???", "给我举个例子好吗？", "能只用一句话回答吗？", "请给我提示好吗？", "我刚才说过了。",
])
async def test_plain_chat_excludes_commands_and_output_constraints(message):
    from mathtutor.application.argument_review import proposes_math_question

    reviewer = Reviewer("数学命题")
    assert not await proposes_math_question(reviewer, message)
    assert not reviewer.requests


@pytest.mark.asyncio
@pytest.mark.parametrize("text,act,expected", [
    ("我出去取下快递。", "闲聊", ArgumentAct.ASIDE),
    ("把完整思路和结果都展示一下。", "求解", ArgumentAct.REQUEST),
    ("他写的是“请给出结果”。", "求解", ArgumentAct.OTHER),
])
async def test_discussion_routes_do_not_authorize_quoted_commands(text, act, expected):
    tutor = Reviewer(json.dumps(dict(act=act, claim="", basis="", support="待定")))
    observed = await review_turn(tutor, "原题", text, initial=False)
    assert observed is expected
    if observed is ArgumentAct.ASIDE:
        context = {"pending_argument": "gap", "probe_count": 1}
        assert feedback(context, observed, english=False)
        assert context == {"pending_argument": "gap", "probe_count": 1}


@pytest.mark.asyncio
async def test_solution_receipt_requires_matching_reply_and_original_discussion():
    from unittest.mock import AsyncMock
    from mathtutor.application.argument_review import disclosed_answer
    from mathtutor.application.discussion_notebook import record_solution

    reply = r"因此答案为 \sqrt{3}。"
    for quote in ("无", None, "答案为三", "计算结果"):
        assert not await disclosed_answer(Reviewer(quote), "计算结果", reply, None, local=False)
    assert await disclosed_answer(Reviewer(r"答案为 \\sqrt{3}"), "计算结果", reply, None, local=False)
    context = new_notebook("原问题")
    store = AsyncMock()
    store.load.return_value = context
    await record_solution(store, "owner", "cycle", "different", "stale")
    store.save.assert_not_awaited()
    for turn in ("delivered", "replay"):
        await record_solution(store, "owner", "cycle", context["problem_id"], turn)
    store.save.assert_awaited_once()
    assert context["solution_seen"] and context["solution_turn_id"] == "delivered"
    assert context["assessments"] == []
