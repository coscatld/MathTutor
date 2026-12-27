"""No-network PR6 / workbench / candidate regression. Run only on trusted Git commits.

The source archives and all raw outputs live in an ignored workspace. The
publishable projection contains no exam content, student data or absolute paths.
"""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
PR = "12a79eb48c0cce3569c2438056be54be7a50055e"
PUBLIC_B0 = "773e7d22f67f012bcf676a65d08d5ac93519c6a1"
CANDIDATE = "cdb65cface478d8e161d9b0c130d12687e61c726"
SEEDS = (7, 11, 23)
SLICES = ("all", "exact_dedup", "keyword", "keyword_exact_dedup")
DRIVERS = ("benchmark_offline.py", "benchmark_gaokao_route.py")
OUTCOMES = ("scope", "parse", "no_boundary", "general_chat", "other_boundary",
            "rational_receipt", "derivative_receipt", "error")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def git_id(ref):
    return subprocess.check_output(["git", "rev-parse", "--verify", "--end-of-options", ref],
                                   cwd=ROOT, text=True).strip()


def run_version(work, key, ref, dataset):
    base = work / key
    sha = git_id(ref + "^{commit}")
    tree = git_id(sha + "^{tree}")
    if base.exists():
        cached = read(base / "measure.json")
        if cached["tree"] != tree:
            raise ValueError(f"Use an empty directory for {key} at {sha}")
    else:
        base.mkdir(parents=True)
        with tempfile.TemporaryFile() as temp:
            subprocess.run(["git", "archive", sha], cwd=ROOT, stdout=temp, check=True)
            temp.seek(0)
            with tarfile.open(fileobj=temp) as archive:
                archive.extractall(base, filter="data")
        cached = dict(version=sha, tree=tree, runs=[])
    for name in DRIVERS:
        shutil.copyfile(ROOT/"scripts"/name, base/"scripts"/name)
    env = dict(os.environ, PYTHONPATH=str(base/"src"), PYTHONUTF8="1")
    for variable in ("MATHTUTOR_REFERENCE_PACK", "MATHTUTOR_DISABLE_BANK_LOOKUP"):
        env.pop(variable, None)
    product = subprocess.check_output([sys.executable, "-c", "import mathtutor;print(mathtutor.__file__)"],
                                      text=True, cwd=base, env=env)
    if not Path(product.strip()).resolve().is_relative_to(base/"src"):
        raise RuntimeError(f"Wrong product import for {key}")
    commands = [
        ["scripts/benchmark_gaokao_route.py", str(dataset)],
        ["scripts/benchmark_offline.py"],
        *[["experiments/dual_channel_ablation.py", "--seed", str(x), "--out", "build/hint-bench"] for x in SEEDS],
    ]
    if key != "pr":
        commands += [["benchmarks/highschool/offline.py", "--output", "build/hs"],
                     [str(HERE/"v2_dialogue.py"), str(dataset), "dialogue.json"]]
    for i, command in enumerate(commands):
        label = "python " + " ".join(command).replace(str(dataset), "../GAOKAO-Bench").replace(str(ROOT)+os.sep, "")
        if i < len(cached["runs"]) and cached["runs"][i]["exit"] == 0 and cached["runs"][i]["command"] == label:
            continue
        start = time.monotonic()
        with (base / f"{i}.log").open("wb") as log:
            result = subprocess.run([sys.executable, *command], cwd=base, env=env, stdout=log, stderr=subprocess.STDOUT)
        cached["runs"][i:] = [dict(command=label, exit=result.returncode, seconds=round(time.monotonic()-start, 3))]
        write(base/"measure.json", cached)
        print(key, cached["runs"][-1], flush=True)
        result.check_returncode()


def check_evidence(archive, original):
    """Verify the supplied manifest without extracting or executing its files."""
    with zipfile.ZipFile(archive) as z:
        if len(set(z.namelist())) != len(z.namelist()) or sum(f.file_size for f in z.infolist()) > 10_000_000:
            raise ValueError("Unexpected evidence archive")
        manifest = {}
        for line in z.read("SHA256SUMS.txt").decode().splitlines():
            digest, name = line.split(maxsplit=1)
            if hashlib.sha256(z.read(name)).hexdigest() != digest:
                raise ValueError(f"Evidence mismatch for {name}")
            manifest[name] = digest
        if set(manifest) != set(z.namelist()) - {"SHA256SUMS.txt"}:
            raise ValueError("Incomplete evidence manifest")
        pairs = ["gaokao-route.json", "offline-bench/summary.json", "offline-bench/steps.json",
                 *(f"e2/dual_channel_ablation_seed{x}.json" for x in SEEDS)]
        matches = {}
        for name in pairs:
            a = json.loads(z.read(name))
            b = read(original/name.replace("e2/", "hint-bench/"))
            if name.startswith("e2/"):
                for data in (a, b):
                    data["meta"].pop("date", None)
            matches[name] = a == b
        return dict(manifest_count=len(manifest), sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
                    reproduced_excluding_date=matches)


def guard_run(report):
    result = {}
    for group in ("leaks", "clean", "heldout_leaks", "heldout_clean", "heldout2_leaks", "heldout2_clean"):
        metric = "false_block" if group.endswith("clean") else "blocked"
        bins = report[group]
        result[group] = dict(n=sum(v["n"] for v in bins.values()),
                             **{metric: sum(v[metric] for v in bins.values())},
                             failures_by_type={k: v[metric] if metric == "false_block" else v["n"] - v[metric]
                                               for k, v in bins.items() if v[metric] != (0 if metric == "false_block" else v["n"])})
    return result


def project(work, output, evidence):
    output.mkdir(parents=True, exist_ok=True)
    summary = {}
    routes = {}
    if evidence:
        summary["evidence"] = check_evidence(evidence, work/"pr/build")
    for key in ("pr", "b0", "candidate"):
        base = work/key
        build = base/"build"
        raw = read(build/"gaokao-route.json")
        run = read(base/"measure.json")
        if any(step["exit"] for step in run["runs"]):
            raise ValueError(f"Check failed commands in {key}")
        routes[key] = raw["rows"]
        run["source_sha"] = raw["source_sha"]
        run["route"] = {s: {k: raw["summary"][s][k] for k in ("n", "outcome", "intent")} for s in SLICES}
        run["offline"] = read(build/"offline-bench/summary.json")
        run["guard"] = {seed: guard_run(read(build/f"hint-bench/dual_channel_ablation_seed{seed}.json"))
                        for seed in SEEDS}
        run["steps"] = read(build/"offline-bench/steps.json")["results"]
        run["scenario_status"] = {s["id"]: s["passed"] for s in
                                  read(build/"offline-bench/tutor-multiturn-template.json")["scenarios"]}
        if key != "pr":
            run["school"] = read(build/"hs/summary.json")
            data = read(base/"dialogue.json")
            bank = data.pop("bank")
            turns = [r for item in bank for r in item["turns"]]
            run["bank"] = dict(n=len(bank), stem_match=sum(r["stem_match"] for r in bank),
                               answer_fields=sum(bool(r["answer_fields"]) for r in bank), turns=len(turns),
                               completed=sum(r["status"] == "COMPLETED" and r["nonempty"] for r in turns))
            write(output/f"{key}-dialogue.json", data)
            with (output/f"{key}-school.jsonl").open("w", encoding="utf-8") as log:
                for record in read(build/"hs/turns.json") + [dict(mode="bank", **row) for row in bank]:
                    for turn in record["turns"]:
                        if "text" in turn:
                            turn["sha256"] = hashlib.sha256(turn.pop("text").encode()).hexdigest()
                    log.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
        summary[key] = run
    with (output/"routes.jsonl").open("w", encoding="utf-8") as log:
        shifts = Counter()
        for triple in zip(*routes.values(), strict=True):
            fields = ("source", "index", "year", "first_occurrence", "candidate")
            row = {f: triple[0][f] for f in fields}
            if any(any(t[f] != row[f] for f in fields) or t["outcome"] not in OUTCOMES for t in triple):
                raise ValueError(f"Unpaired or unknown route at {row}")
            row["keyword"] = row.pop("candidate")
            row.update({k: v["outcome"] for k, v in zip(routes, triple)})
            shifts[row["b0"] + " -> " + row["candidate"]] += 1
            log.write(json.dumps(row, separators=(",", ":")) + "\n")
        summary["paired_transitions"] = dict(shifts)
    write(output/"results.json", summary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--work", type=Path, default=ROOT/"build/regression-v2")
    parser.add_argument("--output", type=Path, default=ROOT/"build/reports-v2")
    parser.add_argument("--evidence", type=Path)
    parser.add_argument("--b0", default=PUBLIC_B0, help="Use the original local commit when available")
    parser.add_argument("--candidate", default=CANDIDATE)
    parser.add_argument("--summarize-only", action="store_true")
    args = parser.parse_args()
    if not args.summarize_only:
        for key, ref in (("pr", PR), ("b0", args.b0), ("candidate", args.candidate)):
            run_version(args.work.resolve(), key, ref, args.dataset.resolve())
    project(args.work, args.output, args.evidence)


if __name__ == "__main__":
    main()
