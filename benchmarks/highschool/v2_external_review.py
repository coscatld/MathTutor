"""Regenerate the input-only annotation register for the public GAOKAO slice.

Reviewed labels below are a code reviewer's interpretation of the stems.
They are not labels supplied by the exam publisher and never feed the product.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

if __package__:
    from .v2_external_data import EXAM
else:
    from v2_external_data import EXAM

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.benchmark_gaokao_route import EXPECTED, MATCH, SOURCE_SHA, load_input

KINDS = {"F": "Fill-in-the-Blank", "O": "Open-ended_Questions", "M": "MCQs"}
# Explicit derivative or nontrivial single-variable calculus, including function tangents.
# The full positive list is pinned rather than defaulting all unrecognized stems to calculus.
CORE = {
    "II_F": [7, 25, 29, 38, 40, 53, 59, 68, 70],
    "I_F": [33, 35, 47, 51, 54, 70],
    "II_M": [3, 43, 48, 69, 96, 110, 148, 156, 182, 202, 215],
    "I_M": [2, 50, 97, 109, 150, 168, 179, 211],
    "II_O": [3, 8, 14, 16, 21, 26, 29, 35, 43, 47, 52, 56, 62, 69, 81, 85, 90, 95, 100, 105, 111, 119],
    "I_O": [3, 8, 14, 18, 21, 26, 30, 35, 42, 46, 51, 56, 72, 75, 81, 90, 95, 99, 105, 109],
}
ADJACENT = {
    "I_F": [22],
    "II_M": [10, 146, 158],
    "I_M": [10, 16, 52, 86, 102, 135, 152, 153],
}
CONIC = {"II_O": [30, 86], "I_O": [7, 31, 34, 86, 110, 111], "I_M": [171]}
STRAY_PRIME = {"II_F": [35, 69], "I_F": [32], "II_M": [205]}
# Second-pass review. Include only missed nontrivial calculus candidates. These are not added to a scored set.
ADDED = {"I_F": [46], "I_M": [22, 44, 105, 162], "II_M": [40, 105, 209], "I_O": [61, 67, 121]}
# These must not be silently repaired from other sources or counted as clean automatic evaluation inputs.
QUARANTINE = {
    "I_M10": "option_abs_bar", "I_M153": "missing_symbol_in_statement", "I_M179": "broken_formula",
    "I_O42": "broken_formula", "I_O46": "ambiguous_abs_bars", "I_O51": "broken_exponent",
    "II_M205": "ambiguous_norm", "I_O31": "undefined_point_or_circle", "II_O30": "undefined_point_or_circle",
}
WARN = {
    "II_O26": "exam_footer", "I_O21": "exam_footer", "II_O69": "exam_footer", "I_O67": "exam_footer",
    "II_M105": "trailing_latex", "I_O121": "stray_character",
}
# The cube probability question is a known route regression outside both calculus filters.
REGRESSION = {"II_F53", "I_F70", "I_F80"}
NEAR = (
    ("II_F59", "I_F54"), ("II_F35", "I_F32"), ("II_M110", "I_M109"),
    ("II_M156", "I_M150"), ("II_M158", "I_M152"), ("II_M215", "I_M211"),
    ("II_M10", "I_M10"), ("II_O30", "I_O31"), ("II_O86", "I_O86"),
    ("II_O8", "I_O8"), ("II_M40", "I_M44"), ("II_M105", "I_M105"),
    ("II_M210", "I_M206"), ("II_M183", "I_M180"), ("II_M145", "I_M142"), ("I_M80", "II_M85"),
)
SECOND = re.compile(
    r"可导|微分|切点|法线|最大|最小|最值|增区间|减区间|增函数|减函数|零点|[fgh]['’′]|"
    r"函数.*(?:成立|不等|恒|根|参数)|\\ln|\\log|e\^|(?<![a-z])x\^\{?[34]|函数|[fgh]\(|连续|相切|"
    r"有且仅有|斜率|曲线.*[增减]|最[优多少]|恒成立|^21\.", re.I)


def identity(key, i):
    return f"{key}{i}"


def review(root):
    tags = {}
    for label, subset in [("core", CORE), ("elementary", ADJACENT), ("conic", CONIC),
                          ("stray_prime", STRAY_PRIME), ("supplement", ADDED)]:
        for key, indices in subset.items():
            for i in indices:
                qid = identity(key, i)
                if qid in tags:
                    raise ValueError(f"Duplicated annotation {qid}")
                tags[qid] = label
    related = {q: pair[0] for pair in NEAR for q in pair}
    split = {}
    for (part, _), ids in EXAM.items():
        for key in ids:
            qid = re.sub(r"^(I+)", r"\1_M", key)
            family = related.get(qid, qid)
            if split.setdefault(family, part) != part:
                raise ValueError(f"Same exam group in both splits: {family}")
    rows, seen, hits, extra = [], set(), set(), set()
    for source in sorted(EXPECTED):
        paper, kind = source.split("_", 1)
        key = paper+"_"+next(short for short, long in KINDS.items() if long == kind)
        for i, year, question in load_input(root, source):
            qid = identity(key, i)
            compact = re.sub(r"\s+", "", question)
            keyword = bool(MATCH.search(compact))
            if keyword:
                hits.add(qid)
            elif SECOND.search(re.sub(r"\$|\\(?:mathrm|left|right|quad)", "", compact)):
                extra.add(qid)
            if qid not in tags and qid not in REGRESSION:
                continue
            family = related.get(qid, qid)
            rows.append(dict(id=qid, year=year, keyword=keyword, first=compact not in seen,
                             tag=tags.get(qid, "regression_only"), family=family,
                             sha256=sha256(compact.encode()).hexdigest(), image_required=False,
                             quarantine=QUARANTINE.get(qid), warning=WARN.get(qid),
                             model_group=split.get(family), route_regression=qid in REGRESSION))
            seen.add(compact)
    if hits != {q for q, tag in tags.items() if tag != "supplement"}:
        raise ValueError("Annotation IDs do not cover the frozen first screen")
    if not {q for q, tag in tags.items() if tag == "supplement"} <= extra:
        raise ValueError("Supplement missing from secondary screen")
    first = [r for r in rows if r["keyword"] and r["first"]]
    clean = [r for r in rows if r["tag"] in {"core", "supplement"} and not r["quarantine"] and r["first"]]
    return dict(revision=SOURCE_SHA, raw=len(hits), unique=len(first), secondary_raw=len(extra),
                tags=dict(Counter(r["tag"] for r in first)),
                quarantine=dict(Counter(r["tag"] for r in first if r["quarantine"])),
                supplement=sum(r["tag"] == "supplement" for r in rows),
                retained_calculus=len(clean), grouped_calculus=len({r["family"] for r in clean}),
                rows=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    report = review(args.source)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print({k: v for k, v in report.items() if k != "rows"})
