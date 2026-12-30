"""Constraint evaluation between MathParser and Tutor.

Parser failure is not semantic ambiguity. Clarification is allowed only when
at least two reasonable readings exist, they disagree on the answer, and the
current utterance cannot disambiguate them.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

from mathtutor.application.input_normalizer import NormalizedInput, normalize_input
from mathtutor.application.math_operation_scope import requires_unstructured_math
from mathtutor.solving.parser import ParseOutcome, parse_problem

_CJK = re.compile(r"[\u4e00-\u9fff]")
_CONCEPT_CARRIER = re.compile(r"(解释|为什么|为何|怎么会|如何理解|什么意思|能不能|是否可以)")
_ADVANCED_LATEX = re.compile(
    r"\\(lim|sin|cos|tan|log|ln|sum|int|infty|to|overline|begin)\b"
)
_JUXTAPOSED_NUMBER = re.compile(r"相邻的 number 与 number")
_JUXTAPOSED_VAR = re.compile(r"相邻的 var 与 var")
_RADICAL_SCOPE = re.compile(
    r"根号\s*([A-Za-z0-9]+)\s*(?:\+|加)\s*([A-Za-z0-9]+)",
    re.IGNORECASE,
)


class ConstraintStatus(StrEnum):
    PASS = "PASS"
    REPAIRED = "REPAIRED"
    SOFT_FAIL = "SOFT_FAIL"
    NEED_CLARIFICATION = "NEED_CLARIFICATION"
    HARD_FAIL = "HARD_FAIL"


@dataclass(frozen=True, slots=True)
class AmbiguousReading:
    label: str
    rendering: str


@dataclass(frozen=True, slots=True)
class ConstraintResult:
    status: ConstraintStatus
    raw_text: str
    normalized_text: str
    repairs: tuple[str, ...]
    parse: ParseOutcome | None = None
    interpretations: tuple[AmbiguousReading, ...] = ()
    clarification_prompt: str = ""
    reason: str = ""
    boundary_receipt: dict | None = None

    @property
    def solver_text(self) -> str:
        return self.normalized_text or self.raw_text


def evaluate_constraints(text: str) -> ConstraintResult:
    """Normalize → parse → decide. Never maps parser failure to clarification."""
    normalized = normalize_input(text)
    if not normalized.normalized.strip() and not str(text or "").strip():
        return ConstraintResult(
            status=ConstraintStatus.HARD_FAIL,
            raw_text=normalized.raw,
            normalized_text="",
            repairs=normalized.repairs,
            reason="empty_input",
        )

    from mathtutor.application.discussion_notebook import school_task
    if requires_unstructured_math(normalized.raw) or school_task(normalized.raw):
        return ConstraintResult(
            status=ConstraintStatus.SOFT_FAIL,
            raw_text=normalized.raw,
            normalized_text=normalized.normalized,
            repairs=normalized.repairs,
            reason="unsupported_operation",
        )

    from mathtutor.solving.elementary_geometry import rectangle_area_task
    geometry = rectangle_area_task(normalized.raw)
    if geometry and geometry.status in {"underdetermined", "infeasible"}:
        return ConstraintResult(
            status=ConstraintStatus.SOFT_FAIL, raw_text=normalized.raw,
            normalized_text=normalized.normalized, repairs=normalized.repairs,
            reason="rectangle_area_" + geometry.status,
            clarification_prompt=geometry.boundary_message(), boundary_receipt=geometry.receipt(),
        )

    parse = parse_problem(normalized.normalized)
    if parse.code == "resource_limit":
        return ConstraintResult(
            status=ConstraintStatus.HARD_FAIL, raw_text=normalized.raw,
            normalized_text=normalized.normalized, repairs=normalized.repairs,
            parse=parse, reason="resource_limit",
        )
    ambiguity = _semantic_ambiguity(normalized, parse)
    if ambiguity is not None:
        return ambiguity

    if parse.kind == "parsed" and parse.problem is not None:
        status = (
            ConstraintStatus.REPAIRED if normalized.repairs else ConstraintStatus.PASS
        )
        return ConstraintResult(
            status=status,
            raw_text=normalized.raw,
            normalized_text=normalized.normalized,
            repairs=normalized.repairs,
            parse=parse,
            reason="structured_parse",
        )

    if parse.kind == "unsupported" and not _soft_fail_candidate(normalized, parse):
        return ConstraintResult(
            status=ConstraintStatus.SOFT_FAIL,
            raw_text=normalized.raw,
            normalized_text=normalized.normalized,
            repairs=normalized.repairs,
            parse=parse,
            reason="unsupported_family",
        )

    if _soft_fail_candidate(normalized, parse) or parse.kind == "unparseable":
        return ConstraintResult(
            status=ConstraintStatus.SOFT_FAIL,
            raw_text=normalized.raw,
            normalized_text=normalized.normalized,
            repairs=normalized.repairs,
            parse=parse,
            reason="parser_failed",
        )

    if not normalized.normalized.strip():
        return ConstraintResult(
            status=ConstraintStatus.HARD_FAIL,
            raw_text=normalized.raw,
            normalized_text="",
            repairs=normalized.repairs,
            parse=parse,
            reason="empty_after_normalize",
        )

    return ConstraintResult(
        status=ConstraintStatus.SOFT_FAIL,
        raw_text=normalized.raw,
        normalized_text=normalized.normalized,
        repairs=normalized.repairs,
        parse=parse,
        reason=parse.reason or parse.kind,
    )


def boundary_response(constraint: ConstraintResult) -> str:
    from mathtutor.application.message_intent import is_open_math_question

    if constraint.status is not ConstraintStatus.SOFT_FAIL or is_open_math_question(constraint.raw_text):
        return ""
    if constraint.reason in {"rectangle_area_underdetermined", "rectangle_area_infeasible"}:
        return constraint.clarification_prompt
    if boundary_discussion_allowed(constraint):
        # Local parser coverage is not an answer-disclosure or teaching gate.
        return ""
    return ("这条输入还不能可靠地解析为完整题目。请补充已知条件、要求和完整表达式，"
            "并检查括号、运算符和等号两边；我不会猜测缺失的条件或直接给出数值答案。")


_SPATIAL_RELATION = re.compile(
    r"\b(?:north(?:east|west)?|south(?:east|west)?|east|west|left|right|up|down|forward|backward)(?:ward)?s?\b"
    r"|\b(?:above|below|behind|between|opposite|adjacent|beside|in front of|next to|relative to|"
    r"facing|faces|turns?|moves?|grids?|diagonal|orientation|rotat(?:e[ds]?|ion)|translat(?:e[ds]?|ion)|"
    r"reflect(?:ed|ion)?|flips?|fold(?:ed)?|(?:counter[- ]?|anti[- ]?)?clockwise)\b"
    r"|面朝|面向|朝向|朝[东南西北]|[东南西北](?:侧|方|边|面)|[上下左右前后](?:侧|方|边|面|转)"
    r"|[向往][东南西北上下左右前后]|顺时针|逆时针|旋转|平移|翻转|折叠|相邻|正对|对面",
    re.I,
)
_SPATIAL_QUERY = re.compile(
    r"\b(?:where|which|what|who|how|find|determine|calculate|choose|select|identify|"
    r"is|are|does|will|would|can)\b[^?？]{0,240}[?？]"
    r"|\b(?:find|determine|calculate|choose|select|identify)\b"
    r"|哪[个里边侧面方]|几[步格次]|是否|能否|求|判断|计算|选出", re.I,
)


def _spatial_word_task(raw: str) -> bool:
    """Permit a described transformation or relation to reach ungraded teaching.

    Spatial questions often contain no equation. Require a request and multiple
    spatial cues, not an isolated direction or just a question mark.
    """
    if not _SPATIAL_QUERY.search(raw) or len(_SPATIAL_RELATION.findall(raw)) < 2:
        return False
    if len(re.findall(r"[A-Za-z]+|[\u4e00-\u9fff]", raw)) < 7:
        return False
    # A formula cut off before the question or instructions still needs repair.
    return not re.search(r"[a-zA-Z0-9)）]\s*[+*/=^≤≥−-]\s*(?:$|[\n,，.。;；?!？！])", raw)


def boundary_discussion_allowed(constraint: ConstraintResult) -> bool:
    """Retain a stated mathematical object without claiming its conditions are complete."""
    text = constraint.raw_text.strip().rstrip("。？?.")
    spatial = _spatial_word_task(constraint.raw_text)
    if spatial:
        # Ignore only presentation wrappers and a sequence of option labels
        # when balancing delimiters. The model receives the original text.
        text = re.sub(r"<([a-zA-Z_]+)>([^<>]*)</\1>", r"\2", text).strip()
        labels = r"(?<![^\s:：,，;；])([A-Ha-h]|\d{1,2})[）)](?=\s|[\u4e00-\u9fff])"
        if len(set(re.findall(labels, text))) >= 2:
            text = re.sub(labels, "", text)
    if not text or re.search(r"[=+*/^<>≤≥−-]$|猜猜|猜测|\bguess\b", text, re.I):
        return False
    # Printed problem headers may mix full- and half-width delimiters. TeX
    # escaped braces are set delimiters or an array's left brace, not groups.
    text = text.translate(str.maketrans("（）［］", "()[]"))
    text = re.sub(r"\\[{}]", "", text)
    # An opening parenthesis can mark a blank in a choice question.
    if all(re.search(letter + r"[.．]", text) for letter in "ABCD"):
        text = re.sub(r"\(\s*\$?\s*(?=A[.．])", "", text)
    text = text.replace(r"\infty", "∞")
    # A half-open interval deliberately uses unlike delimiters.
    grouped = re.sub(r"[\[(]\s*[-+−a-zA-Z0-9∞.]+\s*[,，]\s*[-+−a-zA-Z0-9∞.]+\s*[)\]]", "", text)
    if any(grouped.count(left) != grouped.count(right) for left, right in (("(", ")"), ("[", "]"), ("{", "}"))):
        return False
    from mathtutor.application.discussion_notebook import school_task
    from mathtutor.application.message_intent import is_judgment_question
    # A prose proposition can be discussed without a parseable expression.
    if (constraint.reason == "unsupported_operation" and not re.search(r"[=+*/^<>≤≥−-]", text)
            and is_judgment_question(constraint.raw_text)):
        return True
    return bool(spatial or school_task(text) or (constraint.parse and constraint.parse.kind == "unsupported")
                or (len(re.findall(r"\d+", text)) >= 2 and re.search("长方形|正方形|求面积|求体积", text))
                or (constraint.reason == "unsupported_operation" and re.search(r"\d|[xyz]|\\frac", text))
                or re.search(r"[0-9A-Za-z)]\s*=\s*[-+0-9A-Za-z(]", text))


def _semantic_ambiguity(
    normalized: NormalizedInput, parse: ParseOutcome
) -> ConstraintResult | None:
    """True ambiguity: ≥2 readings, different answers, no local disambiguation."""
    source = f"{normalized.raw} {normalized.normalized}"
    radical = _RADICAL_SCOPE.search(source)
    if radical:
        inner, rest = radical.group(1), radical.group(2)
        prompt = f"这里的根号是作用于 {inner}，还是作用于 {inner}+{rest}？"
        return _clarification(
            normalized,
            parse,
            (
                AmbiguousReading(f"sqrt({inner})+{rest}", f"\\sqrt{{{inner}}}+{rest}"),
                AmbiguousReading(f"sqrt({inner}+{rest})", f"\\sqrt{{{inner}+{rest}}}"),
            ),
            prompt,
            "radical_scope",
        )

    if parse.kind != "ambiguous":
        return None

    reason = parse.reason or ""
    if _JUXTAPOSED_NUMBER.search(reason):
        left, right = _juxtaposed_operands(normalized.normalized, r"(\d+)\s+(\d+)")
        if left and right:
            prompt = f"这里的 {left} 和 {right} 是两位数 {left}{right}，还是 {left} 乘 {right}？"
            return _clarification(
                normalized,
                parse,
                (
                    AmbiguousReading("concat", f"{left}{right}"),
                    AmbiguousReading("product", f"{left}\\times{right}"),
                ),
                prompt,
                "juxtaposed_numbers",
            )
    if _JUXTAPOSED_VAR.search(reason):
        left, right = _juxtaposed_operands(normalized.normalized, r"\b([A-Za-z])\s+([A-Za-z])\b")
        if not left:
            glued = re.search(r"\b([A-Za-z])([A-Za-z])\b", normalized.normalized)
            if glued:
                left, right = glued.group(1), glued.group(2)
        if left and right:
            prompt = f"这里的 {left} 和 {right} 是相乘，还是两个不同的未知数？"
            return _clarification(
                normalized,
                parse,
                (
                    AmbiguousReading("product", f"{left}{right}"),
                    AmbiguousReading("two-variables", f"{left}, {right}"),
                ),
                prompt,
                "juxtaposed_variables",
            )
    return None


def _clarification(
    normalized: NormalizedInput,
    parse: ParseOutcome,
    interpretations: tuple[AmbiguousReading, ...],
    prompt: str,
    reason: str,
) -> ConstraintResult:
    return ConstraintResult(
        status=ConstraintStatus.NEED_CLARIFICATION,
        raw_text=normalized.raw,
        normalized_text=normalized.normalized,
        repairs=normalized.repairs,
        parse=parse,
        interpretations=interpretations,
        clarification_prompt=prompt,
        reason=reason,
    )


def _juxtaposed_operands(text: str, pattern: str) -> tuple[str, str]:
    match = re.search(pattern, text)
    if not match:
        return "", ""
    return match.group(1), match.group(2)


def _soft_fail_candidate(normalized: NormalizedInput, parse: ParseOutcome) -> bool:
    blob = f"{normalized.raw} {normalized.normalized}"
    if parse.kind == "unsupported":
        return bool(_CONCEPT_CARRIER.search(blob) or _CJK.search(normalized.raw))
    if parse.kind == "unparseable":
        return True
    return False


__all__ = [
    "AmbiguousReading",
    "ConstraintResult",
    "ConstraintStatus",
    "evaluate_constraints",
    "boundary_response",
    "boundary_discussion_allowed",
]
