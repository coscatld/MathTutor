"""Integration boundaries for the teaching decision and the evidence it reads."""
from types import SimpleNamespace

import pytest

from mathtutor.application.argument_review import ArgumentAct, feedback, guide_turn, requested_help
from mathtutor.application.evidence_projection import teaching_evidence
from mathtutor.learning import diagnostic_probes as probes
from mathtutor.learning.knowledge_tracing.bkt import BKTParameters, shadow_bkt
from mathtutor.learning.knowledge_tracing.events import evidence_category, evidence_summary, valid_events
from mathtutor.learning.knowledge_tracing.mapped_dkt import forecast_for
from mathtutor.learning.knowledge_tracing.model_package import load_bundled
from mathtutor.learning.knowledge_tracing.service import StudentStateService
from mathtutor.pedagogy.adaptive_dialogue import build_adaptive_context
from mathtutor.pedagogy.teaching_plan import choose_plan
from test_adaptive_dialogue import event, state
from test_main_sync_evidence_contract import context, fact


@pytest.fixture
async def service():
    tracking = await StudentStateService.create_memory()
    yield tracking
    await tracking.engine.dispose()


async def test_delayed_verdict_uses_submission_cutoff_and_retraction_keeps_slot(service):
    await service.record_submission("a", event_id="s", response_fingerprint="1", **context())
    await service.record_help("a", event_id="hint", **context())
    await service.append_event(fact("options", 0, "options_exposed", student_id="a"))
    first = await service.record_attempt("a", assessment_id="v", attempt_id="v",
        submission_event_id="s", correctness="correct", **context())
    assert first.independent_target
    assert (await service.summary("a"))["totals"]["independent"] == 1
    await service.invalidate("a", event_id="excluded", invalidates_event_id=first.event_id)
    reopened = {**context(), "cycle_id": "other", "session_id": "new"}
    again = await service.record_attempt("a", assessment_id="v2", attempt_id="v2", correctness="correct", **reopened)
    assert again.prior_task_attempt and again.prior_help_event_ids == ("hint",)
    assert evidence_category(again) == "diagnostic"
    assert (await service.prepare_replay("a"))["evidence_summary"]["totals"]["independent"] == 0


@pytest.mark.parametrize(("kind", "expected"), [
    ("help_presented", "assisted"), ("options_exposed", "diagnostic"), ("help_possibly_exposed", "unknown"),
])
def test_replay_and_model_use_the_same_exposure_gate(kind, expected):
    rows = [event(3, problem_revision="canonical", submission_event_id="raw"),
            fact("raw", 2, "attempt_submitted", student_id="student-A", skill_ids=("linear_isolation",)),
            fact("exposure", 1, kind, student_id="student-A")]
    assert evidence_category(valid_events(rows)[-1]) == expected
    assert forecast_for(load_bundled(), rows, ["linear_isolation"])["history_updates"] == 0
    assert evidence_summary(rows)["totals"][expected] == 1
    assert teaching_evidence(rows, ["linear_isolation"])["independent_items"] == 0


async def test_forecasts_are_replaceable_and_frozen_even_on_retraction(service, monkeypatch):
    model = BKTParameters(version="synthetic", initial=0.5, learn=0.1, slip=0.2, guess=0.2)
    skill = "linear_isolation"
    task = {**context(), "skill_ids": [skill]}
    first = await service.record_attempt("a", assessment_id="one", attempt_id="one", correctness="correct", **task)
    history = await service.events("a")
    assert shadow_bkt(history, [skill], {})[skill]["estimate"] is None
    tracked = StudentStateService(service.engine, bkt_parameters={skill: model})
    tracked.source_model = load_bundled()
    monkeypatch.setattr(tracked.source_model, "predict_proba", lambda *_: 1 / 0)
    frozen = await tracked.prepare_prediction("a", prediction_id="presentation:next", at_presentation=True,
        **{**task, "problem_revision": "new", "cycle_id": "next"})
    assert frozen["bkt_shadow"][skill]["estimate"] == pytest.approx(.82)
    assert frozen["frozen_forecast"]["controls_teaching"] is False
    assert history == await tracked.events("a")
    await tracked.invalidate("a", event_id="remove", invalidates_event_id=first.event_id)
    assert await tracked.presentation("a", "next") == frozen
    assert shadow_bkt(await tracked.events("a"), [skill], {skill: model})[skill]["estimate"] is None


async def test_current_reason_and_help_override_the_forecast_and_share_a_budget(monkeypatch):
    model = load_bundled()
    monkeypatch.setattr(model, "predict_proba", lambda *_: .97)
    snapshot = await build_adaptive_context(state([event(i) for i in range(1, 4)], model),
                                            "student-A", ["linear_isolation"])
    assert snapshot["strategy"] == "lighter_scaffold"
    notebook = {"probe_count": 2}
    assert feedback(notebook, ArgumentAct.GAP, english=True)
    guide_turn(snapshot, act=ArgumentAct.GAP, mode="check", notebook=notebook, local=True)
    assert snapshot["strategy"] == "neutral" and snapshot["reason_codes"] == ["NEED_JUSTIFICATION"]
    assert requested_help(notebook, "hint", english=True)
    assert not notebook.get("diagnostic_probe")
    assert feedback(notebook, ArgumentAct.BARE, english=True) is None


def test_graph_suggests_a_check_and_new_evidence_retires_it():
    parent = ("equality_preservation",)
    rows = [event(i, "incorrect", skill_ids=parent) for i in (1, 2)]
    rows.append(event(3, "incorrect"))
    evidence = teaching_evidence(rows, ["linear_isolation"])
    assert evidence["independent_incorrect_items"] == 1
    context = dict(learner_evidence=evidence, skill_ids=["linear_isolation"], assessments=[],
                   stuck_count=0, help_without_progress=0, progress=[], help_fingerprints=[])
    _, plan = choose_plan(context, SimpleNamespace(action="GIVE_HINT", effective_assistance_level=1))
    assert "CHECK_RELATED_PREREQUISITE" in plan.reason_codes
    assert set(plan.evidence_refs) == {e.assessment_id for e in rows}
    rows.append(event(4, skill_ids=parent))
    assert teaching_evidence(rows, ["linear_isolation"])["prerequisite"] is None


@pytest.mark.parametrize("domain", probes.DOMAINS)
def test_same_family_cannot_confirm_a_pattern(domain):
    first = probes.choose_probe(domain, [])
    same = next(p for p in probes.catalog(domain)
                if p.family == first.family and p.purpose == "diagnostic" and p != first)
    rows = [dict(probe_id=p.probe_id, answer=str(p.answer), independent=True) for p in (first, same)]
    assert probes.diagnostic_state(domain, rows)["supported_rule"] is None
    assert probes.choose_probe(domain, rows).family != first.family


@pytest.mark.parametrize("helped", [False, True])
def test_review_exposure_survives_switch_to_tutoring(tmp_path, helped):
    from test_learning_loop import BASE, DOMAIN, PREFIX, body, correct, episode, tutor_problem
    from test_tutor_p0 import client_at

    with client_at(tmp_path / "review.db") as client:
        probe = episode(client.post(PREFIX + "/start", json={"domain": DOMAIN}))
        if helped:
            assert client.post(PREFIX + "/help", json=body(probe)).status_code == 200
        tutor_problem(client, probe["question"]["statement"], correct(probe))
        observed = client.get(BASE + "/student-evidence").json()["items"][0]
        assert observed["correctness"] == "correct"
        assert not observed["first_target"]
        if helped:
            assert observed["evidence_kind"] == "post_solution"


def test_withdrawn_error_cannot_trigger_another_diagnosis_or_practice_offer():
    from mathtutor.application.evidence_projection import teaching_practice_focus

    old = event(1, "incorrect", misconception_codes=("sign_flip",))
    excluded = fact("exclude", 2, "evidence_invalidated", student_id=old.student_id, invalidates_event_id=old.event_id)
    context = dict(skill_ids=list(old.skill_ids), problem_type="linear", progress=[], stuck_count=0,
                   help_without_progress=0, help_fingerprints=[], assessments=[{
                       "assessment_id": old.assessment_id, "invalid_claims": ["old"],
                       "math_validity": "invalid", "misconception_candidates": ["sign_flip"]}])
    assert teaching_practice_focus(context)[0]
    context["learner_evidence"] = teaching_evidence([old, excluded], old.skill_ids)
    _, plan = choose_plan(context, SimpleNamespace(action="GIVE_HINT", effective_assistance_level=1))
    assert "VERIFIED_ERROR" not in plan.reason_codes and not teaching_practice_focus(context)[0]
    assert context["assessments"][0]["assessment_id"] == old.assessment_id


def test_uncertain_review_retains_the_disclosure_limit_until_explicit_solution():
    notebook = {}
    feedback(notebook, ArgumentAct.QUESTION, english=True)
    feedback(notebook, ArgumentAct.OTHER, english=True)
    assert not notebook.get("diagnostic_probe")
    assert requested_help(notebook, "hint", english=True)
    assert requested_help(notebook, "solution", english=True) is None
    assert "pending_argument" not in notebook


def test_declining_a_probe_closes_the_question_without_a_model_call(tmp_path):
    from mathtutor.api.product_state import get_product_state
    from test_argument_review import Reviewer
    from test_tutor_p0 import client_at, send, summary

    with client_at(tmp_path / "stop.db") as client, client.websocket_connect("/api/v2/math-tutor/ws") as ws:
        tutor = Reviewer("数学命题")
        get_product_state().controller.chat_responder = tutor
        send(ws, "send_message", "q", {"text": "任意两个连续的奇数一定互质吗？"})
        tutor.label = "G"
        send(ws, "send_message", "a", {"text": "是的，因为它们不一样。"})
        assert summary(client)["problem_context"]["diagnostic_probe"]
        calls = len(tutor.requests)
        send(ws, "send_message", "stop", {"text": "跳过"})
        assert not summary(client)["problem_context"]["diagnostic_probe"]
        assert len(tutor.requests) == calls and not tutor.messages
