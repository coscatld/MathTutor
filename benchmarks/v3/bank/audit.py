"""Release checks with an independent solver, split checks and question-blind probes."""

from collections import Counter
from fractions import Fraction as F
from math import gcd

from .build import LABELS, SIZE, SPLITS, VERSION, digest, metadata, serialize
from .checks import require, solve
from .templates import DOMAINS, TEMPLATES

BY_FAMILY = {value[0]: key for key, value in TEMPLATES.items()}
FIELDS = {
    "id",
    "domain",
    "family",
    "difficulty",
    "split",
    "question",
    "choices",
    "answer",
    "explanation",
    "verification",
}


def validate_row(row, split):
    require(set(row) == FIELDS, "unexpected schema")
    key = BY_FAMILY.get(row["family"])
    require(key is not None and row["split"] == split, "family or split mismatch")
    require(all(row[k] == v for k, v in metadata(key).items()), "incorrect metadata")
    require(row["verification"] == VERSION, "wrong verifier")
    question = row["question"]
    require(row["id"] == "mt3_" + digest(question)[:20], "id mismatch")
    require(isinstance(row["choices"], list) and len(row["choices"]) == 4, "choice count")
    options = list(map(F, row["choices"]))
    require(
        list(map(str, options)) == row["choices"] and len(set(options)) == 4,
        "equivalent or noncanonical choices",
    )
    require(len({(x > 0, x.denominator, len(str(x))) for x in options}) == 1, "surface cue")
    expected = solve(key, question)
    require(expected in options, "answer missing from options")
    i = options.index(expected)
    require(row["answer"] == LABELS[i], "incorrect key")
    require(row["explanation"].endswith(f"。故结果为 {expected}。"), "incorrect explanation result")
    return i, sorted(options).index(expected)


def probes(rows):
    """All ties are scored by uniform random choice over maxima, without random noise."""
    values = Counter(x for r in rows for x in r["choices"])
    sums = Counter()
    for r in rows:
        choices = list(map(F, r["choices"]))
        indices = list(map(sorted(choices).index, choices))
        nums = [abs(v.numerator) for v in choices]
        scores = {
            "first": [1, 0, 0, 0],
            "minimum": [-i for i in indices],
            "maximum": indices,
            "median_pair": [int(i in (1, 2)) for i in indices],
            "positive": [int(x > 0) for x in choices],
            "small_denominator": [-x.denominator for x in choices],
            "integer": [int(x.denominator == 1) for x in choices],
            "shortest": [-len(str(x)) for x in choices],
            "frequent": [values[s] for s in r["choices"]],
            "rare": [-values[s] for s in r["choices"]],
            "closest_to_mean": [-abs(x - sum(choices) / 4) for x in choices],
            "most_divisible_by_60": [gcd(n, 60) for n in nums],
            "nearest_neighbor": [-min(abs(n - m) for m in nums if n != m) for n in nums],
            "middle_of_range": [-abs(2 * n - min(nums) - max(nums)) for n in nums],
        }
        i = LABELS.index(r["answer"])
        for name, arr in scores.items():
            sums[name] += F(arr[i] == max(arr), arr.count(max(arr)))
    return {k: round(float(v / len(rows)), 6) for k, v in sums.items()}


def audit(corpus):
    """Reject missing cells, mixed families, mismatched results and duplicate items."""
    require(set(corpus) == set(SPLITS), "wrong split names")
    require(len(BY_FAMILY) == len(TEMPLATES) == 48, "family count")
    families = {split: {r["family"] for r in corpus[split]} for split in SPLITS}
    overlap = families["dev"] & families["test"]
    require(not overlap, "family shared across splits")
    require((len(families["dev"]), len(families["test"])) == (36, 12), "wrong split sizes")
    slots = Counter()
    ids, stems, sets, answers = set(), set(), set(), set()
    report = {
        "format": "MathTutor-v3",
        "verification": VERSION,
        "total": 0,
        "families": len(TEMPLATES),
        "per_family": SIZE,
        "splits": {},
    }
    for split in SPLITS:
        rows = corpus[split]
        for row in rows:
            i, rank = validate_row(row, split)
            slots[row["family"], i, rank] += 1
            ids.add(row["id"])
            stems.add(row["question"])
            sets.add(tuple(sorted(row["choices"])))
            answers.add((row["family"], row["choices"][i]))
            require(len({gcd(F(v).numerator, 60) for v in row["choices"]}) == 1, "modular cue")
        n = len(rows)
        report["total"] += n
        report["splits"][split] = {
            "rows": n,
            "families": len(families[split]),
            "sha256": digest(serialize(rows)),
            "domains": {
                domain: sum(r["domain"] == domain for r in rows) for domain in DOMAINS.values()
            },
            "difficulty": {str(d): sum(r["difficulty"] == d for r in rows) for d in range(1, 4)},
            "answers": {label: sum(r["answer"] == label for r in rows) for label in LABELS},
            "question_blind_accuracy": probes(rows),
        }
    n = report["total"]
    require(n == len(TEMPLATES) * SIZE, "unexpected number of rows")
    require(
        len(ids) == len(stems) == len(sets) == len(answers) == n,
        "duplicate id, prompt, option set or intra-family answer",
    )
    require(
        len(slots) == len(TEMPLATES) * 16 and set(slots.values()) == {SIZE // 16},
        "unbalanced position/rank",
    )
    report.update(
        reverified=n,
        distinct_questions=len(stems),
        distinct_choice_sets=len(sets),
        overlap_families=len(overlap),
        position_rank_per_family=SIZE // 16,
    )
    return report
