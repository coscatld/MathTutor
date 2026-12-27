"""Audit frozen public probes against archived exercise groups and local product text.

Use only source-controlled product snapshots. Never search a user's personal notes or model logs.
The historical attempt filenames, not the contents of the conversations, establish prior exposure.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

if __package__:
    from .v2_external_data import group
else:
    from v2_external_data import group


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def normalize(text):
    return re.sub(r"[^\w]", "", text.casefold().replace("_", ""))


def prior(history):
    old = [row["group"] for split in ("dev", "test") for row in read(history/"public"/f"{split}.json")]
    full = history/"full_20261016"
    manifest = full/"exposure_manifest.json"
    tasks = read(manifest)["records"]
    done = {p.stem for p in (full/"attempts").glob("*.json")}
    related = {t["group"] for t in tasks if t["id"] in done}
    location = {t["group"] for t in tasks if t["id"] in done and t["id"].startswith("MTB-mistake_location-")}
    info = dict(legacy_count=len(old), catalog_count=len(tasks),
                matching_attempts=sum(t["id"] in done for t in tasks),
                manifest_sha256=sha256(manifest.read_bytes()).hexdigest(),
                attempt_ids_sha256=sha256("\n".join(sorted(done)).encode()).hexdigest())
    return dict(legacy=set(old), task=related, location=location), info


def search(root, stems):
    found = set()
    num = 0
    # Public Python/JSON, examples, embedded website demos and the evaluation fixtures.
    for folder in ("src", "web/src", "site", "examples", "benchmarks"):
        for path in (root/folder).rglob("*"):
            if path.suffix not in {".py", ".md", ".js", ".ts", ".tsx", ".vue", ".html", ".json", ".jsonl"}:
                continue
            if not path.is_file() or path.is_symlink():
                continue
            body = normalize(path.read_text(encoding="utf8"))
            found.update(g for g, text in stems.items() if text in body)
            num += 1
    if not num:
        raise ValueError("Missing product snapshot")
    return found, num


def audit(inputs, history, b0, m):
    stems = {}
    partitions = {}
    for item in inputs:
        g = item["group"]
        stem = item["text"].rsplit("\n请直接给出", 1)[0].split("\nStep 1 - ", 1)[0]
        if g != group(stem) or partitions.setdefault(g, item["split"]) != item["split"]:
            raise ValueError("Invalid question hash or split collision")
        stems[g] = normalize(stem)
    signals, info = prior(history)
    for name, root in [("B0", b0), ("M", m)]:
        signals[name], info[name+"_files"] = search(root, stems)
    rows = []
    for g, split in partitions.items():
        item = next(i for i in inputs if i["group"] == g)
        rows.append(dict(group=g, split=split, task=item["task"], prior=[k for k, v in signals.items() if g in v]))
    return dict(sources=info, groups=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("inputs", "history", "b0", "m", "output"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    result = audit(read(args.inputs), args.history, args.b0, args.m)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(json.dumps(result, indent=2)+"\n", encoding="utf8")
    for split in ("dev", "holdout"):
        print(split, {signal: sum(signal in x["prior"] for x in result["groups"] if x["split"] == split)
                       for signal in ("legacy", "task", "location", "B0", "M")})
