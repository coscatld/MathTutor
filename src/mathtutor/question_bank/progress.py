"""Per-owner evidence for bank exercises; no mastery or DKT writes."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert

from mathtutor.learning.knowledge_tracing.schema import learning_loop_episodes as episodes
from .highschool import lookup


def _domain(q):
    return "bank:" + q["parent"]


async def mutate(engine, sid, q, fn):
    domain = _domain(q)
    key = (episodes.c.student_id == str(sid), episodes.c.domain == domain)
    async with engine.begin() as conn:
        # Take SQLite's writer lock before reading so that help cannot be lost
        # if a second tab submits an answer at the same time.
        await conn.execute(insert(episodes).values(student_id=str(sid), domain=domain,
                           payload={"items": {}}).on_conflict_do_nothing())
        saved = (await conn.execute(select(episodes.c.payload).where(*key))).scalar_one()
        result = fn(saved, datetime.now(timezone.utc))
        await conn.execute(episodes.update().where(*key).values(payload=saved))
        return result


def _item(payload, q):
    return payload["items"].setdefault(q["id"] + "." + q["revision"], {})


async def note_exposure(engine, student_id, stem: str):
    q = lookup(stem)
    if engine is None or not q or q["scope"] != "numeric":
        return
    await mutate(engine, student_id, q, lambda payload, _: _item(payload, q).update(helped=True))


async def history(engine, sid):
    async with engine.connect() as conn:
        rows = await conn.execute(select(episodes.c.domain, episodes.c.payload).where(
            episodes.c.student_id == str(sid), episodes.c.domain.like("bank:%")))
        return dict(rows.all())


def summary(q, payload, now):
    record = payload.get("items", {}).get(q["id"] + "." + q["revision"], {})
    due = payload.get("due_at")
    return {**record, "due_at": due, "review_round": payload.get("review_round", 0),
            "due": bool(due and not record.get("helped") and not record.get("attempts") and datetime.fromisoformat(due) <= now)}


def act(payload, q, now, action, answer):
    from mathtutor.learning import review_schedule
    from .highschool import grade

    record = _item(payload, q)
    result = {}
    if action == "hint":
        level = min(record.get("level", 0) + 1, len(q["hints"]))
        record.update(helped=True, level=level)
        result.update(hint=q["hints"][level - 1])
    elif action == "solution":
        record["helped"] = True
        result.update(answer=q["reference_answer"], explanation=q["explanation"])
    elif action in ("checkpoint", "graph"):
        record["helped"] = True
        if action == "checkpoint":
            result.update(checkpoint=q["checkpoint"])
    elif action == "step":
        record["helped"] = True
        result.update(verdict=grade(q["checkpoint_answer"], answer))
    elif action == "practice":
        record["opened"] = True
    elif action == "answer":
        verdict = grade(q["reference_answer"], answer)
        result["verdict"] = verdict
        if verdict != "unchecked":
            first = not record.get("attempts")
            independent = first and not record.get("helped")
            if first:
                record.update(first=verdict, independent=independent, first_at=now.isoformat())
            record.update(last=verdict, attempts=record.get("attempts", 0) + 1)
            if verdict == "refuted":
                result["mistake"] = q["mistake"]
            if independent and verdict == "verified":
                if not payload.get("anchor_at"):
                    payload.update(anchor_at=now.isoformat(), review_round=0,
                                   schedule_version=review_schedule.VERSION, checkpoints={})
                    review_schedule.schedule_next(payload, now)
                elif payload.get("due_at") and datetime.fromisoformat(payload["due_at"]) <= now:
                    review_schedule.checkpoint(payload).update(completed_at=now.isoformat(), question_id=q["id"])
                    payload["review_round"] += 1
                    if payload["review_round"] < len(review_schedule.DAYS):
                        review_schedule.schedule_next(payload, now)
                    else:
                        payload.update(phase="complete", due_at=None)
    return {**result, "progress": summary(q, payload, now)}
