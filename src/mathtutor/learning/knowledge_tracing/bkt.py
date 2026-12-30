"""Optional per-skill BKT, recorded only in pre-task forecasts."""
from pydantic import BaseModel, ConfigDict, Field

from .events import attributed_skill_ids, valid_events


class BKTParameters(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)
    version: str = Field(min_length=1)
    initial: float = Field(ge=0, le=1)
    learn: float = Field(ge=0, le=1)
    guess: float = Field(gt=0, lt=1)
    slip: float = Field(gt=0, lt=1)

    def update(self, prior: float, correct: bool) -> float:
        known = prior * (1 - self.slip if correct else self.slip)
        unknown = (1 - prior) * (self.guess if correct else 1 - self.guess)
        posterior = known / (known + unknown)
        return posterior + (1 - posterior) * self.learn


def shadow_bkt(history, skills, parameters):
    """A missing calibration or observation never produces a mastery score."""
    rows = {skill: {"version": parameters[skill].version if skill in parameters else None,
                    "observations": 0, "estimate": None} for skill in skills}
    if not parameters:
        return rows
    for event in valid_events(history):
        if not event.independent_target:
            continue
        for skill in attributed_skill_ids(event):
            if skill not in rows or skill not in parameters:
                continue
            row, model = rows[skill], parameters[skill]
            prior = row["estimate"] if row["observations"] else model.initial
            row["estimate"] = model.update(prior, event.correctness == "correct")
            row["observations"] += 1
    return rows
