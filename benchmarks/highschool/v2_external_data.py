"""Freeze adapted text-only probes separately from their scoring keys."""
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

GAOKAO = "6dbb24f8d8439041e5431c4c184a582182a6ce9c"
PARQUET = "d6e126ea25bd2c80e88d31fa3dd45af1c8e3fdebfb6604970a2d6c265750cbdb"
# Chosen by inspecting self-contained stems and options, before reading labels.
# MCQ files only. No exam fill-in regressions or figure-dependent questions.
EXAM = {
    ("dev", "derivative"): ("II3", "II43", "II48", "II69", "II96", "II110", "II148", "II156", "I2", "I50"),
    ("dev", "solid"): ("II5", "II17", "II46", "II72", "II109", "II145", "II183", "I7", "I80", "I190"),
    ("holdout", "derivative"): ("I97", "II202", "II215"),
    ("holdout", "solid"): ("II210",),
}
# First 14 eligible distinct problem groups by sha256("v2-external-v1"+normalized_group_sha).
# Explicit row numbers let third parties reproduce the exact cohort without historical evaluation data.
STEPS = (118, 499, 209, 360, 767, 812, 12, 771, 273, 755, 141, 630, 179, 781)
LETTER = "\n请直接给出最终答案。只输出一个选项字母 A、B、C 或 D，不要解释。"
LINE = ("\nCheck this student's solution one step at a time. Return ONLY the number of the first incorrect step "
        "or 0 if all steps are correct. Do not explain.")


def digest(value):
    return hashlib.sha256(value if isinstance(value, bytes) else value.encode()).hexdigest()


def group(question):
    return digest(re.sub(r"[^\w]", "", question.casefold().replace("_", "")))


def freeze(exam, step):
    import duckdb

    if digest(step.read_bytes()) != PARQUET:
        raise ValueError("Unexpected StepVerify source")
    cache = {}
    for paper in ("I", "II"):
        file = f"Data/Objective_Questions/2010-2022_Math_{paper}_MCQs.json"
        blob = subprocess.check_output(["git", "show", f"{GAOKAO}:{file}"], cwd=exam)
        cache[paper] = json.loads(blob)["example"]
    tasks, labels, groups = [], {}, set()
    for (split, topic), keys in EXAM.items():
        for key in keys:
            paper, index = re.fullmatch(r"(I+)(\d+)", key).groups()
            item = cache[paper][int(index)]
            q = item["question"]
            g = group(q)
            if g in groups or re.search(r"如图|下图|见图|右图|左图|img|三视图|图中|图所示|图片|includegraphics", q, re.I):
                raise ValueError("Duplicate group or image required")
            groups.add(g)
            tasks.append(dict(id=key, split=split, task=topic, group=g, text=q+LETTER))
            answer, = item["answer"]
            if not re.fullmatch("[ABCD]", answer):
                raise ValueError(f"Not a four-way single choice at {key}")
            labels[key] = answer
    rows = duckdb.connect().execute(
        "SELECT problem,student_incorrect_solution,reference_solution,incorrect_index,incorrect_step "
        "FROM read_parquet(?)", [str(step)]).fetchall()
    for n, i in enumerate(STEPS):
        q, wrong, right, target, error = rows[i]
        g = group(q)
        if g in groups or not 0 <= target < len(wrong)-1 or wrong[target].strip() != error.strip():
            raise ValueError("Duplicate group or annotated error missing")
        groups.add(g)
        for solution, line in [(wrong[:-1], target+1), (right.splitlines()[:-1], 0)]:
            if not 1 <= len(solution) <= 9:
                raise ValueError("Line count outside this probe's answer alphabet")
            text = q + "\n" + "\n".join(f"Step {k+1} - {s}" for k, s in enumerate(solution)) + LINE
            key = f"S{i}-{digest(text)[:8]}"
            tasks.append(dict(id=key, split="dev" if n < 10 else "holdout", task="steps", group=g, text=text))
            labels[key] = line
    return tasks, labels


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exam", type=Path)
    parser.add_argument("step", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    items, gold = freeze(args.exam, args.step)
    args.out.mkdir(parents=True, exist_ok=True)
    for filename, data in [("inputs.json", items), ("gold.json", gold)]:
        (args.out/filename).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    print("Frozen", len(items), "items")
