"""Adaptive teaching permits direct requests. Explicit stage policies remain configurable."""
import pytest

from mathtutor.application.state_machine import CycleCommand, CycleState
from mathtutor.pedagogy.exceptions import HintRequiredForSolution
from mathtutor.pedagogy.planner import CycleAssistance, PedagogyPlanner, solution_needs_hint
from mathtutor.pedagogy.stage_policy import ADAPTIVE_POLICY, STAGE_POLICIES


def test_default_adaptive_policy_does_not_require_a_hint():
    assert ADAPTIVE_POLICY.min_hints_for_solution == 0
    assert {p.min_hints_for_solution for p in STAGE_POLICIES.values()} == {1}


@pytest.mark.parametrize("state", [CycleState.AWAITING_ATTEMPT, CycleState.AWAITING_RETRY])
def test_explicit_stage_can_still_require_a_hint(state):
    with pytest.raises(HintRequiredForSolution) as raised:
        PedagogyPlanner().plan(state=state, command=CycleCommand.SOLUTION_SHOWN_PERMITTED,
                               policy=STAGE_POLICIES["primary"], assistance=CycleAssistance(explanations_issued=2),
                               verified_ref=object())
    assert raised.value.error_code == "HINT_REQUIRED"


@pytest.mark.parametrize("state,assistance", [
    (CycleState.AWAITING_ATTEMPT, CycleAssistance(hints_issued=1, max_level_issued=2)),
    (CycleState.AWAITING_RETRY, CycleAssistance(max_level_issued=5)),
    (CycleState.SOLVED, CycleAssistance()),
    (CycleState.SOLUTION_SHOWN, CycleAssistance()),
])
def test_hint_issued_or_review_unlocks_solution(state, assistance):
    assert not solution_needs_hint(state, ADAPTIVE_POLICY, assistance)
    action = PedagogyPlanner().plan(state=state, command=CycleCommand.SOLUTION_SHOWN_PERMITTED,
                                    policy=ADAPTIVE_POLICY, assistance=assistance, verified_ref=object())
    assert action.action == "SHOW_SOLUTION"
