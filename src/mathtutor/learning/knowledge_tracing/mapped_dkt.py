"""Read the trained ASSISTments checkpoint for mapped MathTutor skills.

The LSTM cell and the weights stay in ``SourceModelPackage``. This module only
builds the feature vectors that checkpoint already expects, then calls
``predict_proba`` / ``update``. It does not train and it does not authorise
the package: ``controls_teaching`` on a forecast is a product-policy flag.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone

import numpy as np

from mathtutor.learning.knowledge_tracing.assistments2009 import SKILL_MAP
from mathtutor.learning.knowledge_tracing.events import valid_events

MAPPING_VERSION = "assist2009-mt-topic-v1"
EXCLUSIONS = (
    "", "scaffold", "repeat_problem", "unverified_answer_type", "help_before_first_attempt",
    "first_action_unknown", "unverified_first_answer", "contradictory_correct_and_help", "__unknown__",
)
COARSE_TO_PRODUCT = {
    "LINEAR_EQUATION": "linear_isolation",
    "ARITHMETIC": "signed_operations",
    "QUADRATIC_EQUATION": "quadratic_roots",
    "LINEAR_SYSTEM": "system_completeness",
    "POLYNOMIAL_BASIC": "distributive_law",
}


def _product_to_source() -> dict[str, tuple[str, ...]]:
    grouped: dict[str, list[str]] = {}
    for source_id, (product_skill, _name) in SKILL_MAP.items():
        grouped.setdefault(product_skill, []).append(str(source_id))
    return {key: tuple(values) for key, values in grouped.items()}


PRODUCT_TO_SOURCE = _product_to_source()


def expand(skill_ids) -> tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]:
    """Return source ids, mapped product skills, and skills with no source id."""
    sources: list[str] = []
    products: list[str] = []
    unmapped: list[str] = []
    for raw in skill_ids or ():
        fine = COARSE_TO_PRODUCT.get(str(raw), str(raw))
        mapped = PRODUCT_TO_SOURCE.get(fine)
        if not mapped:
            if str(raw) not in unmapped:
                unmapped.append(str(raw))
            continue
        if fine not in products:
            products.append(fine)
        for source in mapped:
            if source not in sources:
                sources.append(source)
    return tuple(sources), tuple(products), tuple(unmapped)


def _layout_ok(package) -> bool:
    skills = getattr(package, "skills", None)
    return bool(skills) and package.item_size == len(skills) + 2 and package.event_size == package.item_size + 14 + len(EXCLUSIONS)


def query_vector(package, source_ids):
    """Fractional source-skill query. A missing mapped id is a refusal, not OOV."""
    if not _layout_ok(package):
        return None
    index = {skill: position for position, skill in enumerate(package.skills)}
    distinct: list[str] = []
    for source in source_ids:
        if source not in index:
            return None
        if source not in distinct:
            distinct.append(source)
    values = np.zeros(package.item_size, np.float32)
    if not distinct:
        values[-1] = 1
        return values
    share = 1 / len(distinct)
    for source in distinct:
        values[index[source]] += share
    return values


def event_vector(package, source_ids, *, correct: bool, prior_problem_seen: bool):
    """One eligible product attempt in the observation layout the weights expect.

    The row is not an ASSISTments record. It uses that schema's numeric slots:
    correct one-hot, label eligible, original, first action 0, no hints,
    one attempt, and the empty exclusion.
    """
    item = query_vector(package, source_ids)
    if item is None:
        return None
    values = np.zeros(package.event_size, np.float32)
    values[: package.item_size] = item
    offset = package.item_size
    values[offset + (1 if correct else 0)] = 1
    values[offset + 3] = 1
    values[offset + 4] = 1
    values[offset + 5] = 1
    values[offset + 11] = math.log1p(1) / math.log(101)
    values[offset + 13] = 1 if prior_problem_seen else 0
    values[offset + 14] = 1
    return values


# Logistic calibration on the ASSISTments 2012 validation fold, with one intercept
# per mapped topic. History is limited to eligible, single-skill prior items.
_TIME_MODEL = "assist2009-dkt-time2012-v1"
_CHECKPOINT = "d30fb23c69ce995874ad6466d7a32ec41accca2f6afcebe2e62dd3603a3c03a4"
_INTERCEPT = {
    "distributive_law": -0.218288727938,
    "fraction_operations": 0.332007088575,
    "linear_isolation": 0.478761497833,
    "quadratic_roots": 0.504876700757,
    "signed_operations": 0.549029406591,
    "system_completeness": 0.557364888517,
}
_WINDOWS = (  # minutes, log1p(success count), log1p(failure count)
    (60, .223439419488, -.263764006429),
    (1440, .0369707751725, -.0641022877039),
    (10080, .036235861196, .0191602589935),
    (43200, .00931331710672, -.112236138636),
)


def _timestamp(text):
    try:
        value = datetime.fromisoformat(text)
        return value if value.tzinfo is not None else None
    except (TypeError, ValueError):
        return None


def _timed_probability(skill, history, probability, now):
    if skill not in _INTERCEPT or not history or not 0 < probability < 1:
        return None
    times = [_timestamp(e.occurred_at) for e in history]
    if now is None or None in times or any(a > b for a, b in zip(times, times[1:])):
        return None
    ages = [(now - t).total_seconds() / 60 for t in times]
    success = [e.correctness == "correct" for e in history]
    right = sum(success)
    z = (_INTERCEPT[skill] + .530746798770 * math.log(probability / (1 - probability))
         + .234389225093 * math.log((1 + right) / (1 + len(history) - right))
         - .028637457229 * math.log1p(ages[-1]))
    for minutes, positive, negative in _WINDOWS:
        recent = [y for age, y in zip(ages, success) if age <= minutes]
        wins = sum(recent)
        z += positive * math.log1p(wins) + negative * math.log1p(len(recent) - wins)
    return 1 / (1 + math.exp(-z))


def _replay(package, history, products):
    """Count exactly the items encoded by the model, once per revision.

    A joint item provides context for a prediction, not a skill grade.
    """
    state = package.initial_state()
    seen = set()
    by_skill = dict.fromkeys(products, 0)
    single = []
    updates = relevant = 0
    for event in valid_events(history):
        if not event.independent_target or not event.problem_revision:
            continue
        sources, observed, _ = expand(event.skill_ids)
        if not sources:
            continue
        vector = event_vector(package, sources, correct=event.correctness == "correct",
                              prior_problem_seen=event.problem_id in seen)
        if vector is None:
            continue
        state = package.update(state, vector)
        seen.add(event.problem_id)
        updates += 1
        overlap = by_skill.keys() & set(observed)
        if overlap:
            relevant += 1
            if len(products) == len(event.skill_ids) == len(observed) == 1:
                single.append(event)
            for skill in overlap:
                by_skill[skill] += 1
    return state, updates, relevant, by_skill, single


def forecast_for(package, history, skill_ids, *, as_of=None) -> dict:
    """Calibrated source-domain probability for the mapped subset of ``skill_ids``."""
    sources, products, unmapped = expand(skill_ids)
    result = {
        "probability": None,
        "probability_source": "none",
        "coverage_status": "unsupported_target",
        "product_runtime_enabled": False,
        "controls_teaching": False,
        "mapping_version": MAPPING_VERSION,
        "source_skill_ids": list(sources),
        "mapped_product_skills": list(products),
        "unmapped_skill_ids": list(unmapped),
        "partial_coverage": bool(sources) and bool(unmapped),
        "learning_effect_verified": False,
        "history_updates": 0,
        "target_skill_ids": list(products),
        "target_history_updates": 0,
        "target_history_by_skill": {skill: 0 for skill in products},
        "reason": "no mapped ASSISTments skill in assist2009-mt-topic-v1; probability stays empty",
    }
    if package is None or not sources:
        return result
    query = query_vector(package, sources)
    if query is None:
        result["reason"] = "trained checkpoint feature layout does not match this package"
        return result
    now = _timestamp(as_of) if as_of is not None else datetime.now(timezone.utc)
    if now is not None:
        # Filter before replay so future corrections cannot invalidate earlier observations.
        history = [e for e in history if (_timestamp(e.occurred_at) or now) <= now]
    state, updates, target_updates, target_by_skill, single = _replay(package, history, products)
    probability = float(package.predict_proba(state, query))
    if not math.isfinite(probability):
        result["reason"] = "trained model returned a non-finite probability"
        return result
    if single and not unmapped and getattr(package, "identity", {}).get("model_sha256") == _CHECKPOINT:
        timed = _timed_probability(products[0], single, probability, now)
        if timed is not None:
            result.update(timed_probability=timed, temporal_model=_TIME_MODEL)
    result.update(
        probability=probability,
        probability_source="assist2009_trained_dkt",
        coverage_status="mapped_source_skills",
        product_runtime_enabled=True,
        controls_teaching=True,
        history_updates=updates,
        target_history_updates=target_updates,
        target_history_by_skill=target_by_skill,
        reason="trained ASSISTments DKT via assist2009-mt-topic-v1; not a calibrated MathTutor mastery grade",
    )
    return result
