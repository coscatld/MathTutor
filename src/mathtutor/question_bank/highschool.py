"""Versioned school exercises. Authored answers never serve as proof of student work."""
from __future__ import annotations

from fractions import Fraction
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import re

from .derivative_sets import FAMILIES as DERIVATIVES
from .solid_sets import FAMILIES as SOLIDS
from .topic_hints import initial_hint

DATA = Path(__file__).parent
FAMILIES = {**DERIVATIVES, **SOLIDS}
# Optional user-supplied pack. Do not put the questions in distributable resources.
PACK_SHA256 = "ca21891df8430785565fb52c755f556c818f0f71d5e1dfe3d3646465022911cc"


def local_references():
    filename = os.environ.get("MATHTUTOR_REFERENCE_PACK")
    if not filename:
        return ()
    path = Path(filename).expanduser()
    try:
        if not path.is_file():
            return ()
        with path.open("rb") as stream:
            data = stream.read(65537)
    except OSError:
        return ()
    if hashlib.sha256(data).hexdigest() != PACK_SHA256:
        return ()
    return json.loads(data)["questions"]


PACK_POINTS = {
    "space": "h1b-u3-p2 h1b-u3-p2 h1b-u3-p4 h1b-u3-p2 h1b-u3-p5 h2a-u1-p2 h2a-u1-p4 h3b-u5-p2 h3b-u5-p2 h3b-u5-p2 h2a-u1-p4 h3b-u5-p2 h1b-u3-p2 h1b-u3-p1 h3b-u5-p2 h3b-u5-p2".split(),
    "diff": ["h2b-u2-p" + key for key in "1221133322314455"],
}


def _rows():
    raw = json.loads((DATA / "curriculum_questions_v2.json").read_text(encoding="utf-8"))
    for code, refs in raw["questions"].items():
        if code.startswith("h"):
            for q in refs:
                yield dict(q, point=code, source="curriculum", license=raw["license"], family=code,
                           hints=initial_hint(code, q["id"]), mistake="", scope="reference")
    for q in local_references():
        _, topic, pos = q["id"].split("-")
        hint, explanation = q["explanation"].split("\n\n推导　")
        yield dict(id=q["id"], text=q["stem"], reference_answer=q["answer"], explanation=explanation,
                   source="MathTutor-HighSchool-32.json", license="User supplied; distribution permission unspecified",
                   point=PACK_POINTS[topic][int(pos)-1], difficulty=("基础", "进阶", "挑战").index(q["tags"][2])+1,
                   family=q["tags"][1], hints=[hint.removeprefix("提示　")], mistake="", scope="reference")
    for key, (point, family, start, mistake, cases) in FAMILIES.items():
        ids = [f"hs-{key}-{i+1}" for i in range(len(cases))]
        for i, (stem, step, value, final, hint, solution) in enumerate(cases):
            yield dict(id=ids[i], text=stem, point=point, difficulty=[1,1,2,2,3][i], family=family,
                       source="MathTutor original", license="Apache-2.0", scope="numeric", parent=ids[0],
                       variants=ids[i+1:]+ids[:i], reference_answer=str(final), explanation=solution,
                       checkpoint=step, checkpoint_answer=str(value), mistake=mistake,
                       hints=[start, f"试着先求出这一步：{step}。", hint])


@lru_cache(maxsize=1)
def questions():
    result = {}
    for row in _rows():
        digest = hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()[:16]
        if row["id"] in result:
            raise ValueError("Duplicate high-school question id")
        result[row["id"]] = dict(row, revision=digest)
    return result


@lru_cache(maxsize=1)
def _index():
    return {q["text"]: q for q in questions().values()}


def lookup(stem: str) -> dict | None:
    if os.environ.get("MATHTUTOR_DISABLE_BANK_LOOKUP") == "1":
        return None
    return _index().get(stem.strip())


def grade(expected: str, answer: str) -> str:
    """One exact real rational, never a substring of prose, a list or a proof."""
    if len(answer) > 96:
        return "unchecked"
    token = answer.strip().replace("−", "-")
    token = re.sub(r"^\\(?:d?frac)\{([+-]?\d+)\}\{(\d+)\}$", r"\1/\2", token)
    if not re.fullmatch(r"[+-]?(?:\d+(?:/\d+|\.\d*)?|\.\d+)", token):
        return "unchecked"
    try:
        return "verified" if Fraction(token) == Fraction(expected) else "refuted"
    except (ValueError, ZeroDivisionError):
        return "unchecked"


def check_answer(stem: str, answer: str) -> str:
    q = lookup(stem)
    return grade(q["reference_answer"], answer) if q and q["scope"] == "numeric" else "unchecked"


def public(q):
    """Answer-free projection; references have no numeric-grading fields."""
    keys = ("id", "revision", "text", "point", "scope", "difficulty", "family", "source", "variants")
    return {k: q[k] for k in keys if k in q} | {"hint_count": len(q["hints"])}
