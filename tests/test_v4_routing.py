"""The fixtures are synthetic structural examples, independent of the real question bank."""
from collections import Counter
from hashlib import sha256
import json

import pytest

from benchmarks.v4 import calibrate as calibration
from mathtutor.application import adaptive_reasoning as router


def _policy(**changes):
    return {
        "version": router.VERSION, "features": list(router.FEATURE_NAMES),
        "intercept": 0.25, "weights": [0.0] * len(router.FEATURE_NAMES), "threshold": 0.25,
        **changes,
    }


def test_stem_features_ignore_options_and_response_contract():
    stem = "求 (x+2)²=16 的解。"
    full = stem + "\nA. 0\nB. 1\nC. 2\nD. 3\n只输出正确选项的一个大写字母。"
    assert router.features(stem) == router.features(full)
    assert router.features(stem) == router.features(full.replace("A. 0", "A）100÷(2-1)"))
    assert router.features(stem) == router.features(stem.replace("²", "^2"))
    assert router.features("(" * 5000)[4] == 8
    assert router.features("a" * 4096) == router.features("a" * 4096 + "9" * 5000)


def test_boundary_ties_clipping_and_default_fallback(monkeypatch):
    assert router.route("x", _policy()) == router.Decision("think", .25, .25)
    assert router.route("x", _policy(threshold=.26)).mode == "fast"
    assert router.route("x", _policy(threshold=1.01, intercept=3)).score == 1
    assert router.route("x", _policy(threshold=1.01, intercept=3)).mode == "fast"
    assert router.route("x", _policy(threshold=-1, intercept=-7)).mode == "think"
    with pytest.raises(ValueError):
        router.route("x", _policy(threshold=float("nan")))
    with pytest.raises(ValueError):
        router.route("x", _policy(weights=[]))
    with pytest.raises(ValueError):
        router.route("x", _policy(version="incorrect"))
    monkeypatch.setattr(router, "_packaged_policy", lambda: _policy(intercept=float("inf")))
    assert router.route("x") == router.Decision("fast")

    def missing():
        raise FileNotFoundError

    monkeypatch.setattr(router, "_packaged_policy", missing)
    assert router.route("x") == router.Decision("fast")
    monkeypatch.setattr(router, "_packaged_policy", lambda: _policy())
    assert router.route("x").mode == "think"
    assert router.route("x", tool_answer="AB").mode == "think"
    assert router.route("x", {}, tool_answer="B") == router.Decision("tool", answer="B")


def _example(group, i):
    variant = group * 96 + i
    hard = i >= 60
    # Correct high-cost predictions concentrate in the more structured inputs.
    stem = f"计算 ((x+{variant})/2)^2+3x-1" if hard else f"计算 {variant}+1"
    return {
        "id": str(variant), "split": "dev", "group": f"g{group}", "text": stem, "gold": "A",
        "tool": "B" if i == 0 else "A" if i < 24 else "",
        "fast": {"prediction": "" if hard else "A", "output_tokens": 10, "latency_ms": 2.0},
        "think": {"prediction": "A" if hard else "B", "output_tokens": 100, "latency_ms": 20.0},
    }


def _payload(change=None):
    lines = []
    for group in range(36):
        for i in range(96):
            row = _example(group, i)
            if change:
                change(row)
            lines.append(json.dumps(row))
    return ("\n".join(lines) + "\n").encode()


@pytest.fixture(scope="module")
def calibrated(tmp_path_factory):
    root = tmp_path_factory.mktemp("v4")
    pairs = root / "pairs.jsonl"
    pairs.write_bytes(_payload())
    args = [str(pairs), "--policy", str(root / "policy.json"),
            "--report", str(root / "report.json"), "--oof", str(root / "oof.jsonl")]
    calibration.main(args)
    report = json.loads((root / "report.json").read_text(encoding="utf-8"))
    ledger = [json.loads(line) for line in (root / "oof.jsonl").read_text(encoding="utf-8").splitlines()]
    return root, args, report, ledger


def test_reproduce_and_compare_all_reference_arms(calibrated):
    root, args, report, ledger = calibrated
    calibration.main([*args, "--check"])
    policy = json.loads((root / "policy.json").read_text(encoding="utf-8"))
    assert report["policy"] == policy
    assert report["input_sha256"] == policy["input_sha256"] == sha256((root / "pairs.jsonl").read_bytes()).hexdigest()
    assert report["status"] == "frozen"
    assert policy["fit_n"] == 36 * 72
    assert len(report["sweep"]) == 202
    assert report["sweep"][0]["output_tokens"] == report["references"]["tool_think"]["output_tokens"]
    assert report["sweep"][-1]["output_tokens"] == report["references"]["tool_fast"]["output_tokens"]
    assert report["references"]["think"]["output_tokens"] == 345600
    assert report["references"]["fast"]["correct"] == 36 * 60
    assert report["selected"]["threshold"] == policy["threshold"]
    assert report["selected"]["feasible"]
    assert report["selected"]["output_tokens"] <= report["calibration_token_cap"]
    assert report["refit"]["output_tokens"] <= report["calibration_token_cap"]
    assert report["selected"]["refit_output_tokens"] == report["refit"]["output_tokens"]
    assert report["nested"]["correct"] == 36 * 95  # wrong tool prediction still counts as wrong
    assert report["nested"]["decisions"] == {"tool": 864, "fast": 1296, "think": 1296}
    assert len(ledger) == len({r["id"] for r in ledger}) == 3456
    assert sum(r["nested_correct"] for r in ledger) == report["nested"]["correct"]
    assert sum(r["nested_output_tokens"] for r in ledger) == report["nested"]["output_tokens"]
    modes = Counter()
    for line in (root / "pairs.jsonl").read_bytes().splitlines():
        row = json.loads(line)
        modes[router.route(row["text"], policy, tool_answer=row["tool"]).mode] += 1
    assert modes == report["refit"]["decisions"]


def test_held_family_labels_cannot_influence_own_score_or_nested_route(calibrated):
    _, _, report, ledger = calibrated
    fold = report["folds"][0]
    held = set(fold["held_groups"])
    assert len(held) == 6 and fold["train_n"] == 2880 and fold["held"]["n"] == 576
    assert len({g for part in report["folds"] for g in part["held_groups"]}) == 36

    def flip(row):
        if row["group"] in held:
            row["gold"] = "B"
            row["think"]["output_tokens"] = 120

    modified, ledger2 = calibration.calibrate(_payload(flip))
    assert modified["folds"][0]["selected"] == fold["selected"]
    assert modified["folds"][0]["held"]["correct"] != fold["held"]["correct"]
    for before, after in zip(ledger, ledger2, strict=True):
        if before["group"] in held:
            assert before["fold"] == after["fold"] == 0
            assert before["score"] == after["score"]
            assert before["nested_mode"] == after["nested_mode"]


def test_infeasible_budget_reports_and_preserves_old_policy(tmp_path):
    def expensive(row):
        row["fast"]["output_tokens"] = 90

    data = tmp_path / "pairs.jsonl"
    data.write_bytes(_payload(expensive))
    policy, report, oof = (tmp_path / name for name in ("policy.json", "report.json", "oof.jsonl"))
    policy.write_bytes(b"unchanged")
    with pytest.raises(SystemExit, match="No feasible"):
        calibration.main([str(data), "--policy", str(policy), "--report", str(report), "--oof", str(oof)])
    assert json.loads(report.read_bytes())["status"] == "infeasible"
    assert policy.read_bytes() == b"unchanged"
    assert not oof.exists()


def test_invalid_rows_and_partial_or_duplicate_cohorts_rejected():
    row = _example(0, 0)
    for bad in (dict(row, split="test"), dict(row, tool="AB"),
                dict(row, fast=dict(row["fast"], latency_ms=float("nan"))),
                dict(row, think=dict(row["think"], output_tokens=-1)), row):
        with pytest.raises(ValueError):
            calibration.calibrate(json.dumps(bad).encode())
    with pytest.raises(ValueError, match="unique"):
        calibration.calibrate(_payload(lambda r: r.update(id="duplicate")))


def test_exact_ridge_solution_and_all_grid_cutoffs_against_direct_decisions():
    rows = []
    for i in range(8):
        # One varying feature gives the centered target -1 / +1 on non-tool rows.
        vector = (2 * (i % 2),) + (0,) * (len(router.FEATURE_NAMES) - 1)
        rows.append(calibration.Pair(
            str(i), str(i), vector,
            calibration.Outcome(True, 0, 0.0) if i >= 6 else None,
            calibration.Outcome(i % 2 == 0, 4, 1.0),
            calibration.Outcome(i % 2 == 1, 16, 3.0),
        ))
    model = calibration._fit(rows)
    assert model["weights"][0] == pytest.approx(1 / (1 + calibration.RIDGE))
    assert model["weights"][1:] == [0] * (len(router.FEATURE_NAMES) - 1)
    scores = calibration._scores(rows, model)
    assert scores["0"] == pytest.approx(-scores["1"])
    for point in calibration._curve(rows, scores):
        direct = calibration._summary(rows, lambda p: calibration._mode(p, scores, point["threshold"]))
        for field in ("correct", "output_tokens", "decisions"):
            assert direct[field] == point[field]


def test_tied_performance_prefers_cheaper_then_more_conservative_threshold():
    rows = [calibration.Pair(str(i), str(i), (0,) * len(router.FEATURE_NAMES),
                             calibration.Outcome(True, 0, 0.0) if i >= 6 else None,
                             calibration.Outcome(True, 2, 1.0), calibration.Outcome(True, 4, 2.0))
            for i in range(12)]
    _, _, sweep, selected = calibration._select(rows, calibration._partition(rows))
    # Tool + think sits on the exact 50% boundary. Fast has the same accuracy at lower cost.
    assert sweep[0]["feasible"] and sweep[0]["output_tokens"] == 24
    assert selected["threshold"] == 1.01
    assert selected["output_tokens"] == 12
    assert selected["decisions"]["fast"] == 6
