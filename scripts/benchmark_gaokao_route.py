"""Probe fresh-turn routing only. No answer generation or leaderboard scoring.

Pass a GAOKAO-Bench checkout at the pinned revision. Verify each set of
question strings, keep answers outside the router, and emit only IDs and labels.
The keyword slice is exploratory, not a verified calculus test set.
"""

import argparse
import asyncio
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from mathtutor.application.bounded_calculus import derivative_question_receipt
from mathtutor.application.bounded_rational_equation import rational_equation_receipt
from mathtutor.application.constraint_layer import (
    boundary_discussion_allowed,
    boundary_response,
    evaluate_constraints,
)
from mathtutor.application.message_intent import (
    ConversationIntent,
    classify_user_message,
)
from mathtutor.application.verification_backend import InProcessVerificationBackend

SOURCE_SHA = "6dbb24f8d8439041e5431c4c184a582182a6ce9c"
MATCH = re.compile(r"导数|切线|单调|极值|极大|极小|\\prime|[fghF]'", re.IGNORECASE)
# SHA-256 over the projected [index,year,question] tuples, preserving whitespace.
EXPECTED = {
    "II_Fill-in-the-Blank": "0c9ccbed9e216bd87f9a06568c7f3da90d473fc57c7d2d996561500e0ed1ef2d",
    "II_MCQs": "516057955cb925b49b5df72fdc6bff4e62fa120eeca4d7249451a51a17c77868",
    "II_Open-ended_Questions": "6385c8334970e3ee04865850d918d6f528dee63e7e985d7381e308072cac1d1c",
    "I_Fill-in-the-Blank": "56b962b22e4c7f52260e9e05f4de6e06e9c048a02e3a5e1f73edd873d5602fde",
    "I_MCQs": "79baee9c34f77f67d9961d51f6327fb76a38a211a0493381cebce0ace2086885",
    "I_Open-ended_Questions": "b2525abf0d26cdbbdaa03eb6ea77c60083d73bb78b794754663edc9eda4cf917",
}


def load_input(root, key):
    kind = "Objective" if key.endswith("MCQs") else "Subjective"
    relative = f"Data/{kind}_Questions/2010-2022_Math_{key}.json"
    path = root / relative
    rows = json.loads(path.read_text(encoding="utf-8"))["example"]
    tuples = [(r["index"], r["year"], r["question"]) for r in rows]
    digest = hashlib.sha256(json.dumps(tuples, ensure_ascii=False).encode()).hexdigest()
    if digest != EXPECTED[key]:
        raise ValueError(f"Unexpected question data: {relative}")
    return tuples


async def route(raw_text, backend):
    r = classify_user_message(raw_text)
    row = {"intent": r.intent.value, "outcome": r.intent.value}
    if r.intent != ConversationIntent.MATH_PROBLEM:
        return row
    text = r.problem_text or raw_text
    c = evaluate_constraints(text)
    row.update(status=c.status.value, reason=c.reason)
    message = boundary_response(c)
    if not message:
        row["outcome"] = "no_boundary"
    elif derivative_question_receipt(text):
        row["outcome"] = "derivative_receipt"
    elif await rational_equation_receipt(text, backend):
        row["outcome"] = "rational_receipt"
    elif boundary_discussion_allowed(c):
        row["outcome"] = "scope"
    elif c.reason not in {"rectangle_area_underdetermined", "rectangle_area_infeasible"}:
        row["outcome"] = "parse"
    else:
        row["outcome"] = "other_boundary"
    return row


def stats(rows):
    return {
        "n": len(rows),
        "intent": dict(Counter(r["intent"] for r in rows)),
        "outcome": dict(Counter(r["outcome"] for r in rows)),
        "reason": dict(Counter(r.get("reason", "not_applicable") for r in rows)),
    }


async def main(root, output):
    backend = InProcessVerificationBackend()
    rows, seen = [], set()
    for key in sorted(EXPECTED):
        for index, year, question in load_input(root, key):
            compact = re.sub(r"\s+", "", question)
            try:
                result = await route(question, backend)
            except Exception as exc:  # noqa: BLE001 - count each error and fail the run after reporting
                result = {"intent": "error", "outcome": "error", "reason": type(exc).__name__}
            rows.append(
                {
                    "source": key,
                    "index": index,
                    "year": year,
                    "first_occurrence": compact not in seen,
                    "candidate": bool(MATCH.search(compact)),
                    **result,
                }
            )
            seen.add(compact)
    candidates = [r for r in rows if r["candidate"]]
    summary = {
        "all": stats(rows),
        "exact_dedup": stats([r for r in rows if r["first_occurrence"]]),
        "keyword": stats(candidates),
        "keyword_exact_dedup": stats([r for r in candidates if r["first_occurrence"]]),
        "per_file": {k: stats([r for r in rows if r["source"] == k]) for k in sorted(EXPECTED)},
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    result = {
        "dataset": "OpenLMLab/GAOKAO-Bench",
        "source_sha": SOURCE_SHA,
        "task": "offline routing only, no answer grading",
        "summary": summary,
        "rows": rows,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return int(any(r["outcome"] == "error" for r in rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path, help=f"GAOKAO-Bench at {SOURCE_SHA}")
    parser.add_argument("--output", type=Path, default=Path("build/gaokao-route.json"))
    args = parser.parse_args()
    raise SystemExit(asyncio.run(main(args.checkout, args.output)))
