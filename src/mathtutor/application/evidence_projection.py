"""Public item evidence counts; no internal prior is displayed as mastery."""
from collections import Counter

from mathtutor.learning.knowledge_tracing.mapped_dkt import COARSE_TO_PRODUCT
from mathtutor.learning.knowledge_tracing.events import (
    attributed_skill_ids, evidence_category, independent_skill_success_ids, valid_events,
)
from mathtutor.learning.skill_graph import SKILLS


def public_evidence(events):
    counts = {"independent": 0, "assisted": 0, "post_solution": 0, "diagnostic": 0, "ungradable": 0}
    for event in valid_events(events):
        category = evidence_category(event)
        if category is None:
            continue
        counts["ungradable" if category == "unknown" else category] += 1
    counts["status"] = "已有独立作答记录，仍需跨题验证" if counts["independent"] else "已看过解答，需换题独立检测" if counts["post_solution"] else "尚无整题独立作答证据"
    return counts


def teaching_evidence(events, skills):
    """Project one owner history for both the lesson planner and free dialogue.

    A joint observation can inform the whole lesson. Only a localized outcome
    can change an individual skill's history or corroborate a DKT suggestion.
    """
    withdrawn = {e.invalidates_event_id for e in events if e.event_type == "evidence_invalidated"}
    timeline = {skill: [] for skill in skills}
    outcomes, errors, references = Counter(), {}, []
    prerequisites = {p: [] for skill in timeline if skill in SKILLS for p in SKILLS[skill].prerequisites}
    extras = {key: set() for key in ("assisted", "post_solution", "joint", "ungradable",
                                      "diagnostic", "choice", "repeat")}
    individual = Counter()
    for event in valid_events(events):
        if event.event_type != "attempt_assessed" or event.duplicate_response:
            continue
        # A new independent success retires only the matching candidate.
        for resolved in independent_skill_success_ids(event):
            errors.pop(frozenset([resolved]), None)
            if resolved in prerequisites:
                prerequisites[resolved].clear()
        attributed = {COARSE_TO_PRODUCT.get(k, k) for k in attributed_skill_ids(event)}
        if event.independent_target and event.correctness == "incorrect":
            for skill in attributed & prerequisites.keys():
                prerequisites[skill].append(event.assessment_id)
        bound = {COARSE_TO_PRODUCT.get(k, k) for k in event.skill_ids}
        if bound.isdisjoint(timeline):
            continue
        category = evidence_category(event)
        if category != "independent":
            if category == "diagnostic" and event.response_format == "single_choice":
                category = "choice"
            extras["ungradable" if category == "unknown" else category or "repeat"].add(event.problem_revision)
            continue
        targets = attributed & timeline.keys()
        if not targets:
            extras["joint"].add(event.problem_revision)
            if not bound.issubset(timeline):
                continue
        else:
            individual[event.correctness] += 1
            for skill in targets:
                timeline[skill].append(event.correctness)
        outcomes[event.correctness] += 1
        references.append(event.assessment_id)
        if event.correctness == "incorrect":
            errors.setdefault(frozenset(attributed or bound), Counter()).update(set(event.misconception_codes))

    # Repetitions on different skills do not corroborate each other.
    active = Counter()
    for counts in errors.values():
        active |= counts
    candidate = max((p for p, ids in prerequisites.items() if len(ids) >= 2),
                    key=lambda p: len(prerequisites[p]), default=None)
    return {
        "as_of_seq": max((e.event_seq for e in events), default=0),
        "withdrawn": [e.assessment_id for e in events if e.event_id in withdrawn and e.assessment_id],
        "evidence_ids": references[-8:], "verified_error_counts": dict(active),
        "prerequisite": candidate, "prerequisite_ids": prerequisites[candidate][-2:] if candidate else [],
        "independent_correct_items": outcomes["correct"], "independent_incorrect_items": outcomes["incorrect"],
        "independent_correct": individual["correct"], "independent_incorrect": individual["incorrect"],
        "independent_items": sum(individual.values()),
        **{f"{kind}_items": len(items) for kind, items in extras.items()},
        "by_skill": {skill: {"independent_correct": values.count("correct"),
                             "independent_incorrect": values.count("incorrect"),
                             "independent_items": len(values), "recent_independent": values[-3:]}
                     for skill, values in timeline.items()},
    }


def current_records(context, key="assessments"):
    """Filter the teaching view without erasing the original submissions."""
    withdrawn = set(context.get("learner_evidence", {}).get("withdrawn", ()))
    return [row for row in context.get(key, ()) if row.get("assessment_id") not in withdrawn]


def prerequisite_gap(context):
    """Only verified local signals (or a failed prerequisite diagnostic) qualify."""
    records = current_records(context)
    if records:
        signals = set(records[-1].get("misconception_candidates", []))
        if "sign_flip" in signals:
            return ("ARITHMETIC",)
        if "wrong_operation" in signals:
            return ("LINEAR_EQUATION",)
    for item in context.get("diagnosis", {}).get("results", []):
        if item["correctness"] == "incorrect" and set(item["skill_ids"]) & {"signed_operations", "fraction_operations"}:
            return ("ARITHMETIC",)
        if item["correctness"] == "incorrect" and set(item["skill_ids"]) & {"distributive_law", "combine_like_terms"}:
            return ("POLYNOMIAL_BASIC",)
    return ()


#: Verified error signal → (problem family → practice skill, guidance).
#: Ordered like the diagnosis rules: the first matching signal wins.
ERROR_PRACTICE = (
    ("sign_flip", {"quadratic_inequality": "substitution_check", "arithmetic": "signed_operations", "linear": "signed_operations",
                   "linear_inequality": "signed_operations", "polynomial": "signed_operations"},
     "这次先练带符号的运算，检查结果的正负号。"),
    ("missing_root", {"quadratic": "quadratic_roots", "quadratic_inequality": "quadratic_roots",
                      "linear_system": "system_completeness"},
     "这次先练把所有解都求出来，最后逐个代回检查有没有漏掉。"),
    ("extraneous_root", {"quadratic": "substitution_check"},
     "这次先练把求出的解代回原式检验，去掉不满足的解。"),
    ("wrong_operation", {"linear": "equality_preservation", "linear_inequality": "equality_preservation",
                         "linear_system": "system_elimination", "polynomial": "combine_like_terms"},
     "这次先练等式两边同做运算，检查移项和常数处理。"),
    ("wrong_value", {"arithmetic": "signed_operations", "linear": "linear_isolation",
                     "polynomial": "combine_like_terms", "quadratic": "quadratic_roots",
                     "linear_system": "system_completeness"},
     "这次先练一步一步写出计算过程，每一步都能检查。"),
)
PRACTICE_ERROR_CODES = frozenset(code for code, _, _ in ERROR_PRACTICE)


def teaching_practice_focus(context):
    """Only independently verified error classes can constrain a new item."""
    counts = context.get("learner_evidence", {}).get("verified_error_counts", {})
    codes = {code for code, count in counts.items() if count >= 2}
    records = current_records(context)
    if records and records[-1].get("math_validity") == "invalid":
        codes.update(records[-1].get("misconception_candidates", []))
    family = context.get("problem_type")
    for code, skills, guidance in ERROR_PRACTICE:
        if code in codes and family in skills:
            return skills[family], guidance
    return "", ""


def review_due(events, skills, *, now=None):
    from datetime import datetime, timezone, timedelta
    now = now or datetime.now(timezone.utc)
    correct = [e for e in valid_events(events) if e.independent_target and e.correctness == "correct"
               and set(e.skill_ids) & set(skills)]
    if not correct:
        return False
    last = max(datetime.fromisoformat(e.occurred_at.replace("Z", "+00:00")) for e in correct)
    return now - last >= timedelta(days=3)
