"""Build the bank, or validate the current files against the frozen manifest."""

import argparse
import json
from pathlib import Path

from .audit import audit
from .build import OUT, REPORT, SPLITS, assemble, serialize
from .checks import require


def inspect(directory):
    corpus = {}
    for split in SPLITS:
        raw = (directory / f"{split}.jsonl").read_bytes()
        rows = [json.loads(line) for line in raw.splitlines()]
        require(raw == serialize(rows).encode("utf-8"), "noncanonical file")
        corpus[split] = rows
    return audit(corpus)


def build(directory):
    corpus = assemble()
    manifest = audit(corpus)
    directory.mkdir(exist_ok=True, parents=True)
    for split in SPLITS:
        (directory / f"{split}.jsonl").write_bytes(serialize(corpus[split]).encode("utf-8"))
    require(inspect(directory) == manifest, "serialization mismatch")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="read and verify; do not generate")
    parser.add_argument("--directory", type=Path, default=OUT)
    parser.add_argument("--report", type=Path, default=REPORT)
    args = parser.parse_args()
    if args.check:
        manifest = inspect(args.directory)
        require(
            manifest == json.loads(args.report.read_text(encoding="utf-8")), "manifest mismatch"
        )
    else:
        manifest = build(args.directory)
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    print(f"Reverified {manifest['reverified']} rows in {manifest['families']} families.")
    for split, info in manifest["splits"].items():
        print(split, info["rows"], info["sha256"])


if __name__ == "__main__":
    main()
