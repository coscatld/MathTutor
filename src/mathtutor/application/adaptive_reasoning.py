"""Choose an inference mode for a standalone four-option request.

The caller supplies a verified choice, if any. Only the problem stem is used
to estimate the difference in answer correctness between the inference modes.
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from functools import lru_cache
from importlib.resources import files
from typing import Mapping
from unicodedata import normalize

FEATURE_NAMES = (
    "numbers", "max_digits", "operators", "relations",
    "nesting", "symbols", "prose", "clauses",
)
VERSION = "choice-gain-v1"
_FIRST_OPTION = re.compile(r"(?m)^[ \t]*[AＡ][.．、:：)）]\s*")
_OPERATORS = re.compile(r"[+\-−×÷*/^√∑∫%]|\\(?:times|cdot|div|d?frac|sqrt|sum|int)\b")
_RELATIONS = re.compile(r"<=|>=|[=<>≥≤≠≈∈]|\\(?:geq?|leq?|neq?)\b")
_SYMBOLS = re.compile(r"(?<![a-zA-Z])[a-zA-Zα-ωΑ-Ω](?![a-zA-Z])")


@dataclass(frozen=True)
class Decision:
    mode: str
    score: float | None = None
    threshold: float | None = None
    answer: str | None = None


def features(text: str) -> tuple[int, ...]:
    """Bounded structural counts. No bank lookup, option contents or topic tags."""
    raw = _FIRST_OPTION.split(text[:4096], maxsplit=1)[0]
    stem = normalize("NFKC", raw.replace("²", "^2").replace("³", "^3"))
    numbers = re.findall(r"\d+", stem)
    depth = peak = 0
    for char in stem:
        if char in "([{":
            depth += 1
            peak = max(peak, depth)
        elif char in ")]}":
            depth = max(0, depth - 1)
    return (
        min(32, len(numbers)),
        min(9, max(map(len, numbers), default=0)),
        min(24, len(_OPERATORS.findall(stem))),
        min(12, len(_RELATIONS.findall(stem))),
        min(8, peak),
        min(16, len(set(_SYMBOLS.findall(stem)))),
        min(160, len(re.findall(r"[\u4e00-\u9fff]|[a-zA-Z]{2,}", stem))),
        min(16, len(re.findall(r"[,;:。?!、\n]", stem.strip()))),
    )


def score(vector: tuple[int, ...], policy: Mapping) -> float:
    """The fitted coefficients already include training-time standardization."""
    if policy["version"] != VERSION or tuple(policy["features"]) != FEATURE_NAMES:
        raise ValueError("Unknown adaptive reasoning policy")
    value = math.fsum([float(policy["intercept"])] + [
        x * float(w) for x, w in zip(vector, policy["weights"], strict=True)
    ])
    if not math.isfinite(value):
        raise ValueError("Non-finite adaptive reasoning score")
    return round(max(-1.0, min(1.0, value)), 8)


@lru_cache(maxsize=1)
def _packaged_policy() -> dict:
    source = files("mathtutor.question_bank").joinpath("v4_policy.json")
    return json.loads(source.read_text(encoding="utf-8"))


def route(text: str, policy: Mapping | None = None, *, tool_answer: str | None = None) -> Decision:
    """Route only after the existing exact solver has had the first attempt."""
    if tool_answer in ("A", "B", "C", "D"):
        return Decision("tool", answer=tool_answer)
    try:
        params = _packaged_policy() if policy is None else policy
        threshold = float(params["threshold"])
        if not -1 <= threshold <= 1.01:
            raise ValueError("Invalid adaptive reasoning threshold")
        gain = score(features(text), params)
    except (OSError, TypeError, KeyError, ValueError, OverflowError):
        # A missing or damaged asset must never silently request a longer call.
        if policy is not None:
            raise
        return Decision("fast")
    return Decision("think" if gain >= threshold else "fast", gain, threshold)
