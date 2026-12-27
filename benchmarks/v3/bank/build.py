"""Deterministic synthesis; verification reads the serialized corpus separately."""

import hashlib
import json
import random
from fractions import Fraction as F
from math import gcd
from pathlib import Path

from .templates import DOMAINS, TEMPLATES

OUT = Path("build/v3/hf/benchmark_v3")
REPORT = Path("docs/eval/v3/bank.json")
VERSION = "exact-rational-dual-v1"
SIZE = 96
LABELS = "ABCD"
SPLITS = ("dev", "test")


def digest(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def metadata(key):
    start = 1 + 4 * ((int(key[1:]) - 1) // 4)
    siblings = [f"{key[0]}{i:02}" for i in range(start, start + 4)]
    holdout = min(siblings, key=lambda k: digest("mtv3-frozen" + k))
    return {
        "domain": DOMAINS[key[0]],
        "family": TEMPLATES[key][0],
        "difficulty": 1 + (start - 1) // 4,
        "split": "test" if key == holdout else "dev",
    }


def bounds(key, params, x):
    """Admissible numerators. All choices share sign, denominator and printed length."""
    n, d = abs(x.numerator), x.denominator
    lo = 10 ** (len(str(n)) - 1)
    hi = 10 * lo - 1
    if key in ("h06", "h07", "s02", "s04", "s06", "s07", "s12"):
        hi = min(hi, d - 1)
    if key == "s09":
        lo, hi = max(lo, d + 1), min(hi, params[0] * d - 1)
    if key == "s10":
        lo = max(lo, 2 * d + 1)
    if key == "s01":
        lo, hi = max(lo, min(params[1:]) * d), min(hi, max(params[1:]) * d)
    if key == "l06":
        hi = min(hi, sum(i * i for i in params[:3]) * d)
    if key == "l08":
        lo = max(lo, max(params[0], params[3]) + 1)
    return lo, hi


def distractors(key, params, x, traps, rank, rng):
    if not x:
        return
    lo, hi = bounds(key, params, x)
    n, d = abs(x.numerator), x.denominator
    sign = 1 if x > 0 else -1
    # Keep only rows where any target rank would be possible, to avoid selection bias.
    if n - lo < 3 or hi - n < 3:
        return
    # Pick independent adjacent gaps instead of clustering three guesses on
    # the target. Distances are bounded using both sides, independent of rank.
    gap = min(n - lo, hi - n) // 3
    modulus = 60
    step = gcd(n, modulus)
    cap = max(1, min(gap, n // 6) // step)
    result = []
    for direction in (-1, 1):
        span = n - lo if direction < 0 else hi - n
        need = rank if sign * direction < 0 else 3 - rank
        # The first neighbor can be a common algebraic slip.
        proposed = [
            abs(v.numerator - n)
            for t in traps
            if (v := F(t) * sign * d).denominator == 1
            and gcd(v.numerator, d) == 1
            and 0 < (v - n) * direction <= cap * step
            and (gcd(v.numerator, modulus) == step)
        ]
        offset = 0
        for j in range(3):
            gap_size = rng.randint(1, cap) * step
            if not j and proposed:
                gap_size = rng.choice(proposed)
            offset += gap_size
            while offset <= span and (
                gcd(n + direction * offset, d) != 1 or gcd(n + direction * offset, modulus) != step
            ):
                offset += 1
            if offset > span:
                return
            if j < need:
                result.append(F((n + direction * offset) * sign, d))
    rng.shuffle(result)
    return result


def generate_family(key, used=None):
    used = set() if used is None else used
    from .generate import draw

    rng = random.Random("mathtutor-v3-families-1" + key)
    slots = [(i, r) for i in range(4) for r in range(4)] * (SIZE // 16)
    rng.shuffle(slots)
    seen, answers = set(), set()
    for i, rank in slots:
        for attempt in range(5000):
            sample = draw(key, rng)
            if sample is None:
                continue
            params, value, why, traps = sample
            value = F(value)
            if params in seen or value in answers:
                continue
            others = distractors(key, params, value, traps, rank, rng)
            if others is None:
                continue
            signature = tuple(sorted(others + [value]))
            if signature in used:
                continue
            used.add(signature)
            seen.add(params)
            answers.add(value)
            others.insert(i, value)
            question = TEMPLATES[key][1].format(*params)
            yield dict(
                id="mt3_" + digest(question)[:20],
                **metadata(key),
                question=question,
                choices=list(map(str, others)),
                answer=LABELS[i],
                explanation=f"{why}。故结果为 {value}。",
                verification=VERSION,
            )
            break
        else:
            raise RuntimeError(f"{key} exhausted at {len(seen)}")


def assemble():
    corpus = {split: [] for split in SPLITS}
    used = set()
    for key in sorted(TEMPLATES):
        for row in generate_family(key, used):
            corpus[row["split"]].append(row)
    for rows in corpus.values():
        rows.sort(key=lambda r: r["id"])
    return corpus


def serialize(rows):
    return "".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in rows)
