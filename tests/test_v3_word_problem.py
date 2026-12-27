"""Natural-language spatial tasks must use the ordinary, ungraded discussion path."""
import pytest

from mathtutor.api.product_state import get_product_state
from mathtutor.application.constraint_layer import (
    ConstraintStatus,
    boundary_response,
    evaluate_constraints,
)
from mathtutor.infrastructure.generative_gateway import CompletionResult, ModelRole
from test_tutor_p0 import client_at, count, send

WS = "/api/v2/math-tutor/ws"
ENGLISH = (
    "In a 4-by-4 grid, a robot moves two squares right, then one square down. "
    "Where is it relative to its starting square?"
)
CHINESE = "一支箭头朝东。将它向右平移三格，再顺时针旋转九十度。计算最终方向。"
OPTIONS = (
    "You face north. Turn right by a quarter turn. Which direction are you facing?\n"
    "A) North\nB) East\nC) West\nReturn one letter in <answer>...</answer>."
)


@pytest.mark.parametrize("problem", [
    ENGLISH, CHINESE, OPTIONS,
    "A blue token is to the right of a white one, and the red one is behind the blue one. "
    "Which token is furthest left? Choose red/white/blue.",
    "Find the direction that a north-facing arrow points after a 90-degree clockwise rotation.",
    "A square is translated to the left and reflected across the vertical axis. "
    "Which side now bears the mark that originally lay on the left?",
    "已知石头位于树的西南侧，树在房子的南边。石头在房子的哪个方向？选项 A）西南 B）东南",
    "小明面朝北，先右转九十度再向前走三步，现在朝哪个方向？",
    "红球位于绿球左侧，蓝球又在绿球右侧。请判断中间是哪一个球。",
])
def test_a_spatial_relation_does_not_require_an_equation(problem):
    result = evaluate_constraints(problem)
    assert result.status == ConstraintStatus.SOFT_FAIL
    assert not boundary_response(result)


@pytest.mark.parametrize("fragment", [
    "2+", "x=", "求三角形的面积", "猜猜x等于多少",
    "一支箭头朝东，顺时针旋转后求方向，x+",
    "A square is moved 2 units left then rotated clockwise. Find (x+3",
    "A square moves north then east. Find x+. Which direction?",
    "A square moves north then east. Guess the final direction?",
    "A north-facing object turns right. Which direction? A) East B) West (2+3",
    "A north-facing object turns right. Which direction? A) East B) West x=",
])
def test_malformed_inputs_are_not_reclassified_as_complete(fragment):
    assert "不能可靠地解析" in boundary_response(evaluate_constraints(fragment))


class _FixedProvider:
    provider_id = "offline-spatial-test"
    model = "fixed-test-model"
    supports_native_tools = False

    def __init__(self):
        self.requests = []

    async def complete(self, messages, **kwargs):
        self.requests.append(messages)
        return CompletionResult(
            text="Follow the two changes of position in order.",
            provider_id=self.provider_id, model=self.model, finish_reason="stop",
            input_tokens=55, output_tokens=10,
        )


@pytest.mark.parametrize("problem", [ENGLISH, CHINESE, OPTIONS])
def test_spatial_tasks_reach_the_existing_gateway_as_ungraded_discussions(tmp_path, problem):
    db = tmp_path / "spatial.db"
    with client_at(db) as client, client.websocket_connect(WS) as ws:
        provider = _FixedProvider()
        state = get_product_state()
        state.learner_settings.update("high", 11)
        state.gateway.register_provider(ModelRole.TUTOR_WRITER, provider)
        frames = send(ws, "send_message", "problem", {"text": problem})
        end = next(f for f in frames if f["event_type"] == "assistant_complete")
        assert end["payload"]["final_text"] == "Follow the two changes of position in order."
        assert end["problem_context"]["lifecycle"] == "discussion"
        assert end["problem_context"]["display_text"] == problem
        assert len(provider.requests) == 1
        assert provider.requests[0][0]["role"] == "system"
        assert provider.requests[0][-1] == {"role": "user", "content": problem}
        assert end["payload"]["verification_notice"]
        assert count(db, "attempt_assessments") == count(db, "learning_events") == 0
        assert count(db, "mastery_evidence") == 0


def test_spatial_context_does_not_unlock_an_incomplete_formula(tmp_path):
    db = tmp_path / "incomplete.db"
    with client_at(db) as client, client.websocket_connect(WS) as ws:
        provider = _FixedProvider()
        get_product_state().gateway.register_provider(ModelRole.TUTOR_WRITER, provider)
        fragment = "A square moves north then east. Find (x+3"
        frames = send(ws, "send_message", "fragment", {"text": fragment})
        end = next(f for f in frames if f["event_type"] == "assistant_complete")
        assert "不能可靠地解析" in end["payload"]["final_text"]
        assert not provider.requests
        assert count(db, "learning_events") == 0
