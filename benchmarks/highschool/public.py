"""Build a reproducible, answer-blind GAOKAO candidate list and score frozen imports.

Nothing here is imported by the tutor or indexer. Local files and row hashes only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

REVISION = "6dbb24f8d8439041e5431c4c184a582182a6ce9c"
URL = "https://github.com/OpenLMLab/GAOKAO-Bench.git"
DETECT = re.compile(r"导数|切线|单调|极值|极大|极小|\\prime|[fghF]'", re.I)
TOPICS = {"solid": ("language", "level", "category", "difficulty"),
          "scratch": ("error_type", "reference_access"), "unimer": ("subset",),
          "gaokao": ("format",), "steps": ()}


def checkout(directory: Path):
    if not directory.exists():
        subprocess.run(["git", "init", "-q", str(directory)], check=True)
        def git(*args):
            subprocess.run(["git", *args], cwd=directory, check=True)
        git("remote", "add", "origin", URL)
        git("config", "remote.origin.promisor", "true")
        git("config", "remote.origin.partialclonefilter", "blob:none")
        git("fetch", "--filter=blob:none", "--depth=1", "origin", REVISION)
        git("checkout", REVISION, "--", "Data/*/2010-2022_Math*.json")
    return directory


def digest(text):
    return hashlib.sha256(text.encode("utf8")).hexdigest()


def screen(root):
    files = sorted((root/"Data").glob("*/2010-2022_Math*.json"))
    if len(files) != 6:
        raise ValueError("Expect six Math I/II files")
    items, raw, total = {}, 0, 0
    for path in files:
        key = str(path.relative_to(root))
        committed = subprocess.check_output(["git", "show", f"{REVISION}:{key}"], cwd=root)
        if path.read_bytes().replace(b"\r\n", b"\n") != committed.replace(b"\r\n", b"\n"):
            raise ValueError(f"Unexpected changes: {key}")
        for i, row in enumerate(json.loads(committed)["example"]):
            total += 1
            question = re.sub(r"\s+", "", row["question"])
            if DETECT.search(question):
                raw += 1
                items.setdefault(digest(question), []).append([path.stem, i])
    return dict(revision=REVISION, total=total, matches=raw, unique=len(items), candidates=items,
                review="pending: relevance, omissions, figures and completeness")


def step_scores(pairs):
    # A target is 0 for a fully correct solution or the physical first error, 1-based.
    if not pairs:
        raise ValueError("No evaluated rows")
    valid = errors = false_positive = exact = tp = fp = fn = 0
    classes = {}
    for target, text in pairs:
        if type(target) != int or target < 0:
            raise ValueError("Expected nonnegative line index")
        compat = re.search(r"\d+", text)
        predicted = int(compat[0]) if compat else 0
        # Upstream computes F1 over the full set of line numbers (including 0).
        classes.setdefault(target, [0, 0, 0])[0] += 1
        classes.setdefault(predicted, [0, 0, 0])[1] += 1
        classes[target][2] += int(target == predicted)
        # Positive class = erroneous solution. Exact localization is separate.
        tp += target > 0 and predicted > 0
        fp += target == 0 and predicted > 0
        fn += target > 0 and predicted == 0
        strict = re.fullmatch(r"\s*([0-9]{1,9})\s*", text)
        valid += bool(strict)
        errors += int(target > 0)
        exact += int(target > 0 and strict is not None and int(strict[1]) == target)
        false_positive += int(target == 0 and strict is not None and int(strict[1]) > 0)
    scores = [(2*matched/(n+m), n) for n,m,matched in classes.values()]
    return dict(n=len(pairs), f1_micro=sum(v[2] for v in classes.values())/len(pairs),
                f1_macro=sum(v for v,_ in scores)/len(scores),
                f1_weighted=sum(v*n for v,n in scores)/len(pairs),
                compat_binary_f1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None,
                first_error=[exact, errors], false_positive=[false_positive, len(pairs)-errors],
                unparsable=len(pairs)-valid)


def score(task, rows, predictions):
    if not rows or len({row["id"] for row in rows}) != len(rows):
        raise ValueError("Need nonempty distinct IDs")
    if task == "steps":
        return step_scores([(row["target"], predictions.get(row["id"], "")) for row in rows])
    buckets = {}
    for row in rows:
        if not row.get("group") or not row.get("split"):
            raise ValueError("Missing source grouping or split")
        if task in {"solid", "scratch", "unimer"} and not row.get("image_sha256"):
            raise ValueError("Missing paired image hash")
        group = "/".join(str(row[k]) for k in TOPICS[task])
        bucket = buckets.setdefault(group, {"n": 0, "matched": 0, "missing": 0, "pending_review": 0})
        if task == "gaokao" and row["format"] == "open":
            bucket["pending_review"] += 1
            continue
        actual = predictions.get(row["id"], "")
        normalize = (lambda s:re.sub(r"\s+", "", s)) if task=="unimer" else (lambda s:s.strip())
        bucket["n"] += 1
        bucket["missing"] += int(not actual.strip())
        bucket["matched"] += int(bool(actual.strip()) and normalize(actual) == normalize(str(row["target"])))
    return buckets


def evaluate(task, rows, predictions):
    partitions = {}
    for row in rows:
        if not row.get("group") or partitions.setdefault(row["group"], row["split"]) != row["split"]:
            raise ValueError("Cross-split group leakage or missing group")
    frozen = [r for r in rows if r["split"] == "test"]
    return score(task, frozen, predictions)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--screen", type=Path, help="New scratch directory or existing pinned sparse checkout")
    parser.add_argument("--task", choices=sorted(TOPICS))
    parser.add_argument("--labels", type=Path)
    parser.add_argument("--predictions", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.screen:
        result = screen(checkout(args.screen))
    elif args.task and args.labels and args.predictions:
        result = evaluate(args.task, json.loads(args.labels.read_text(encoding="utf-8")), json.loads(args.predictions.read_text(encoding="utf-8")))
    else:
        parser.error("Provide --screen or --task, --labels and --predictions")
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
