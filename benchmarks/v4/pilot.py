"""Time both modes on an identical blinded development prefix. Never retain answers."""
import argparse
from collections import defaultdict
import json
import time

from benchmarks.v4.cuda import cuda_engine
from benchmarks.v4.data import PLAN, WORK, digest, lines, read_lines
from benchmarks.v4.run import atomic, exclusive, frozen, validate_wave


def measure(plan, sample, width):
    config = dict(plan, concurrency=width)
    waves = defaultdict(list)
    with cuda_engine(config) as engine:
        engine.warm()
        for i in range(0, len(sample), width):
            part = sample[i:i+width]
            b = i // width
            for arm in (("fast", "think") if b % 2 == 0 else ("think", "fast")):
                rows, wall, peak = engine.run(part, arm, plan["seed"] + 500_000 + i, None)
                for row in rows:
                    row.update(batch_ms=wall)
                validate_wave(rows, part, arm)
                item = dict(n=len(rows), wall_s=wall / 1000, peak_bytes=peak,
                            input_tokens=sum(r["input_tokens"] for r in rows),
                            output_tokens=sum(r["output_tokens"] for r in rows),
                            capped=sum(r["capped"] for r in rows),
                            valid=sum(bool(r["prediction"]) for r in rows))
                print(time.strftime("%H:%M:%S"), width, arm, item, flush=True)
                waves[arm].append(item)
        results = {}
        for arm, group in waves.items():
            seconds = sum(r["wall_s"] for r in group)
            results[arm] = dict(items_per_s=len(sample)/seconds, wall_s=seconds,
                                output_tokens_per_s=sum(r["output_tokens"] for r in group)/seconds)
        peak = max(r["peak_bytes"] for group in waves.values() for r in group)
        per_pair = sum(r["wall_s"] for r in results.values()) / len(sample)
        # C is unknown until calibration. Cost out zero and one additional thinking arm.
        ab = (plan["dev"]["n"] + plan["test"]["n"]) * per_pair
        c = plan["test"]["n"] / results["think"]["items_per_s"]
        return dict(environment=engine.env, waves=waves, arms=results, peak_bytes=peak,
                    headroom_bytes=engine.env["device_memory_bytes"] - peak,
                    paired_items_per_s=2/per_pair, estimate_hours=[ab/3600, (ab+c)/3600])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--widths", nargs="+", type=int, default=[8, 16])
    parser.add_argument("--n", type=int, default=32, choices=range(32, 65))
    args = parser.parse_args()
    plan = json.loads(PLAN.read_text(encoding="utf8"))
    path = WORK / "dev.jsonl"
    frozen("dev", path)
    sample = read_lines(path)[:args.n]
    report = dict(n=len(sample), input_sha256=digest(lines(sample)), results={})
    with exclusive(WORK / "active.lock"):
        for width in args.widths:
            if width <= 0 or args.n % width:
                raise ValueError("Need complete pilot waves")
            report["results"][str(width)] = measure(plan, sample, width)
            atomic(WORK / "pilot.json", report)


if __name__ == "__main__":
    main()
