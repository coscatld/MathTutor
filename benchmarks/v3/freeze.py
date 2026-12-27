"""Deterministic sampling. Only this preparation stage and the grader may open keys."""
import json
import re
from collections import defaultdict
from pathlib import Path

from benchmarks.highschool.v2_external_data import EXAM, LETTER, LINE, STEPS, PARQUET, GAOKAO, digest, group

ROOT = Path("build/v3")
ALPHABET = "ABCD"
SEED = "mathtutor-r3-blind-1"


def rank(value):
    return digest(SEED + value)


def dump(name, value):
    (ROOT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf8")


def prepare_external():
    import duckdb
    import subprocess
    from benchmarks.highschool.v2_external_review import QUARANTINE, WARN

    tasks, keys = [], {}
    old = {x for ids in EXAM.values() for x in ids}
    dev = {x for (stage, _), ids in EXAM.items() if stage == "dev" for x in ids}
    def stem_hash(text):
        stem = re.split(r"(?m)^\s*A[.．、]", text)[0]
        return group(re.sub(r"^\s*\d+[.．]\s*(?:[(（]\s*\d+\s*分[)）])?", "", stem))
    records = {}
    for paper in ["I", "II"]:
        path = f"Data/Objective_Questions/2010-2022_Math_{paper}_MCQs.json"
        data = subprocess.check_output(["git", "show", f"{GAOKAO}:{path}"], cwd=ROOT/"gaokao")
        for i, item in enumerate(json.loads(data)["example"]):
            records[paper+str(i)] = (item, f"{paper}_M{i}")
    seen = {stem_hash(records[x][0]["question"]) for x in old}
    for k in sorted(records, key=rank):
        item, source = records[k]
        q = item["question"]
        g = stem_hash(q)
        if k not in dev:
            if k in old or g in seen or source in QUARANTINE or source in WARN:
                continue
            if re.search(r"如图|下图|见图|右图|左图|img|三视图|图中|图所示|图片|includegraphics|下列图|流程图|框图|图象是|图像是|表中|如表|下表", q, re.I):
                continue
            if re.findall(r"(?m)^[ \t]*([ABCD])[.．、][ \t]*\S", q) != list(ALPHABET):
                continue
            if sum(t["task"] == "exam" for t in tasks) >= 96:
                continue
        seen.add(g)
        key, = item["answer"]
        assert key in ALPHABET and len(key) == 1
        tasks.append(dict(id=k, group=g, task="exam_dev" if k in dev else "exam", text=q + LETTER))
        keys[k] = key
    assert sum(t["task"] == "exam" for t in tasks) == 96
    path = ROOT/"steps.parquet"
    assert digest(path.read_bytes()) == PARQUET
    rows = duckdb.connect().execute(
        "SELECT problem,student_incorrect_solution,reference_solution,incorrect_index,incorrect_step "
        "FROM read_parquet(?)", [str(path)]).fetchall()
    seen = {group(rows[i][0]) for i in STEPS}
    for i in sorted(range(len(rows)), key=lambda i: rank(group(rows[i][0]))):
        q, wrong, right, target, error = rows[i]
        g = group(q)
        if g in seen or not 0 <= target < len(wrong)-1 or wrong[target].strip() != error.strip():
            continue
        pair = [(wrong[:-1], target+1), (right.splitlines()[:-1], 0)]
        if any(not 1 <= len(solution) <= 9 for solution, _ in pair):
            continue
        if len(pair[0][0]) != len(pair[1][0]):
            continue
        if pair[0][0][target].strip() == pair[1][0][target].strip():
            continue
        seen.add(g)
        for solution, line in pair:
            text = q + "\n" + "\n".join(f"Step {k+1} - {s}" for k, s in enumerate(solution)) + LINE
            key = f"S{i}-{digest(text)[:8]}"
            tasks.append(dict(id=key, task="steps", group=g, text=text))
            keys[key] = str(line)
        if sum(t["task"] == "steps" for t in tasks) == 128:
            break
    assert len(keys) == len(tasks) == 244, (len(tasks), len(keys))
    dump("external.json", sorted(tasks, key=lambda x: rank(x["id"])))
    dump("external.keys", keys)


def prompt(row):
    return (row["question"] + "\n" + "\n".join(f"{k}. {v}" for k, v in zip(ALPHABET, row["choices"]))
            + "\n只输出正确选项的一个大写字母。")


def prepare_bank():
    parts = defaultdict(list)
    gold = {}
    for line in (ROOT/"hf/benchmark_v3/test.jsonl").read_text(encoding="utf8").splitlines():
        row = json.loads(line)
        key = row["id"]
        parts[row["domain"], row["family"]].append(dict(id=key, group=row["family"], task=row["domain"],
                                                     text=prompt(row)))
        gold[key] = row["answer"]
    assert len(parts) == 12 and all(len(p) == 96 for p in parts.values()) and len(gold) == 1152
    items = [sorted(v, key=lambda q: rank(q["id"])) for v in parts.values()]
    dump("bank.json", [q for group in items for q in group])
    dump("paired.json", [q for group in items for q in group[:8]])
    dump("bank.keys", gold)


if __name__ == "__main__":
    import sys
    {"external": prepare_external, "bank": prepare_bank}[sys.argv[1]]()
