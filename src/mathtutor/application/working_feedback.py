"""Safe worksheet view. Never expose verifier claims, expected roots or answer keys."""
from __future__ import annotations

from mathtutor.learning.attempt_verifier import Correctness, WORKING_POLICY_VERSION


def working_feedback(attempt, assessment, revision: int, text: str) -> dict:
    """Project only physical line numbers and fixed feedback labels.

    An independently correct final substitution is not evidence for any
    transformations following a failed or unreadable line.
    """
    links = assessment.remaining_requirements
    issue = next((item for item in links if item.get("requirement") in {"revise_step", "clarify_step"}), {})
    failed = issue.get("line")
    rows = []
    previous_line = 0
    steps = attempt.parsed_steps
    for index, step in enumerate(steps):
        line = step.get("line", index + 1)
        if failed is not None and line > failed:
            if index == len(steps) - 1 and issue.get("final_verified") is True:
                status, hint = "verified_final", "末行单独代回原题成立，前面的推导仍需订正"
            else:
                status, hint = "pending", "上游步骤订正后重验"
        elif failed is not None and line < failed:
            status, hint = "verified", "已核验"
        elif len(steps) > 1 and assessment.policy_version != WORKING_POLICY_VERSION:
            status, hint = "unchecked", "本行暂时无法核验"
        elif assessment.correctness is Correctness.UNDETERMINED:
            status, hint = "unchecked", "本行暂时无法核验"
        elif assessment.correctness is Correctness.INCORRECT:
            status = "refuted"
            hint = "与上一行不等价" if previous_line else "未通过原题检验"
        else:
            status, hint = "verified", "已核验"
            if index == len(steps) - 1 and assessment.correctness is Correctness.PARTIAL:
                hint = "本行成立，仍需补齐解答"
        rows.append({"line": line, "previous_line": previous_line, "status": status, "hint": hint})
        previous_line = line
    return {"revision": revision, "text": text, "lines": rows}
