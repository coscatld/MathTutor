"""Desktop exercises HTTP adapter."""

from __future__ import annotations

import asyncio
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from fastapi import APIRouter, Depends, HTTPException

from mathtutor.api.auth_deps import require_student_owner
from mathtutor.api.product_state import get_product_state
from mathtutor.api.routers.learning_settings import _learner_service
from mathtutor.security.scopes import StudentOwnerScope

router = APIRouter()

_QUESTION_BANK = None


def _question_bank():
    """One shared bank: the catalog and its verified problems are static content."""
    global _QUESTION_BANK
    if _QUESTION_BANK is None:
        from mathtutor.question_bank.service import QuestionBankService

        _QUESTION_BANK = QuestionBankService()
    return _QUESTION_BANK


@router.get("/exercise-bank")
async def get_question_bank(
    stage: str | None = None, owner: StudentOwnerScope = Depends(require_student_owner)
) -> dict:
    """Catalog tree for one stage (default: the learner's stage; none set → all stages)."""
    from mathtutor.question_bank.service import STAGES

    if stage is not None and stage not in STAGES:
        raise HTTPException(
            status_code=422, detail="学段只能是 primary、middle 或 high"
        )
    chosen = stage or _learner_service(get_product_state()).current().stage
    return await asyncio.to_thread(_question_bank().tree, chosen)


@router.get("/exercise-bank/points/{code}")
async def get_question_bank_point(
    code: str, owner: StudentOwnerScope = Depends(require_student_owner)
) -> dict:
    detail = await _question_bank().point(code)
    if detail is None:
        raise HTTPException(status_code=404, detail="没有这个知识点")
    return detail


class BankActivity(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["practice", "graph", "checkpoint", "step", "answer", "hint", "solution"]
    answer: str = Field(default="", max_length=96)


def _fetch(question_id, revision):
    from mathtutor.question_bank.highschool import questions

    q = questions().get(question_id)
    if not q:
        raise HTTPException(status_code=404, detail="题目不存在")
    if q["revision"] != revision:
        raise HTTPException(status_code=409, detail="题目已修订，请重新从题库打开。")
    return q


@router.get("/exercise-bank/high-school")
async def high_school_index(owner: StudentOwnerScope = Depends(require_student_owner)) -> dict:
    """A student-specific, answer-free search index, separate from the v2 counts."""
    from datetime import datetime, timezone
    from mathtutor.question_bank.highschool import public, questions
    from mathtutor.question_bank.progress import history, summary

    now = datetime.now(timezone.utc)
    saved = await history(get_product_state().learning_loop.engine, owner.student_id)
    items = []
    for q in questions().values():
        row = public(q)
        if q["scope"] == "numeric":
            row["progress"] = summary(q, saved.get("bank:" + q["parent"], {}), now)
        items.append(row)
    return {"items": items}


@router.get("/exercise-bank/questions/{question_id}")
async def high_school_question(question_id: str, revision: str,
                               owner: StudentOwnerScope = Depends(require_student_owner)) -> dict:
    from mathtutor.question_bank.highschool import public

    return public(_fetch(question_id, revision))


@router.post("/exercise-bank/questions/{question_id}")
async def high_school_activity(question_id: str, revision: str, body: BankActivity,
                               owner: StudentOwnerScope = Depends(require_student_owner)) -> dict:
    from mathtutor.question_bank.progress import act, mutate

    q = _fetch(question_id, revision)
    if body.action == "hint" and not q["hints"]:
        raise HTTPException(status_code=422, detail="此题暂无分级提示。")
    if q["scope"] == "reference":
        if body.action == "graph":
            return {}
        if body.action == "solution":
            return {"answer": q["reference_answer"], "explanation": q["explanation"]}
        if body.action == "hint":
            return {"hint": q["hints"][0]}
        raise HTTPException(status_code=422, detail="参考题不支持自动核验。")
    return await mutate(get_product_state().learning_loop.engine, owner.student_id, q,
                        lambda payload, now: act(payload, q, now, body.action, body.answer))
