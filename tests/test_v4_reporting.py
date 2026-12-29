"""Synthetic trials only. No inference, trained policy or held-out questions."""
import json
import sys

import pytest

from benchmarks.v4.report import main, score


@pytest.fixture
def example():
    questions = [
        dict(id=str(i), answer="A", family=f"g{i//2}", domain="calculus" if i < 2 else "statistics")
        for i in range(4)
    ]
    rows = []
    for arm, predictions, wall in (("fast", "ABCB", 40), ("think", "BAAA", 70), ("adaptive", "AAAC", 100)):
        for i, q in enumerate(questions):
            mode = ("tool", "fast", "think", "tool")[i] if arm == "adaptive" else arm
            rows.append(dict(id=q["id"], group=q["family"], domain=q["domain"], arm=arm, mode=mode,
                             prediction=predictions[i], capped=arm == "think" and i == 3,
                             input_tokens=0 if mode == "tool" else 7,
                             output_tokens={"tool": 0, "fast": 3, "think": 13}[mode],
                             latency_ms=0 if mode == "tool" else 10*(i+1),
                             batch=f"batch-{i//2}", batch_ms=wall,
                             correct=False, ok=True, extras="DO_NOT_PUBLISH"))
    return questions, rows


def test_rescore_preserves_failures_and_uses_each_wall_clock_once(example):
    questions, rows = example
    result = score(rows, questions)
    assert score(reversed(rows), questions) == result
    assert "DO_NOT_PUBLISH" not in json.dumps(result)
    fast, think, adaptive = (result["arms"][arm] for arm in ("fast", "think", "adaptive"))
    assert fast["correct"] == 1 and fast["n"] == 4
    assert fast["batches"] == 2 and fast["wall_ms"] == 80
    assert fast["batch_sizes"] == [2]
    assert fast["items_per_second"] == 50 and fast["output_tokens_per_second"] == 150
    assert think["correct"] == 2 and think["invalid"] == think["capped"] == 1
    assert adaptive["correct"] == 3
    assert adaptive["cot_rate"] == .25 and adaptive["tool_rate"] == .5
    assert think["truncation_rate"] == .25
    assert adaptive["accuracy_ci95_pct"] == [50., 100.]
    assert sum(d["adaptive"]["shared_items_per_second"]
               for d in result["by_domain"].values()) == adaptive["items_per_second"]
    assert adaptive["mean_latency_ms"] == 12.5 and adaptive["p95_latency_ms"] == 30
    assert adaptive["mode_counts"] == dict(tool=2, fast=1, think=1)
    assert (adaptive["input_tokens"], adaptive["output_tokens"], adaptive["total_tokens"]) == (14, 16, 30)
    assert adaptive["mean_total_tokens"] == 7.5
    assert result["by_domain"]["calculus"]["adaptive"]["accuracy"] == 1
    assert "wall_ms" not in result["by_domain"]["calculus"]["adaptive"]
    grouped = result["by_route"]
    assert grouped["tool"]["adaptive"]["n"] == grouped["tool"]["think"]["n"] == 2
    assert grouped["tool"]["adaptive"]["correct"] == 1
    assert grouped["fast"]["think"]["correct"] == 1 and grouped["fast"]["fast"]["correct"] == 0
    pair = result["paired"]["adaptive_minus_fast"]
    assert pair["wins"] == 2 and pair["losses"] == 0 and pair["groups"] == 2
    assert pair["delta_pp"] == 50 and pair["ci95_pp"] == [50, 50]
    # The two tool decisions, including the incorrect one, survive every replay.
    offline = result["offline"]
    assert offline["tool_fast"]["correct"] == 1
    assert offline["tool_think"]["correct"] == 3
    assert offline["tool_adaptive"]["correct"] == 2
    assert all(not any(k.endswith("_ms") or k.endswith("_second") for k in arm) for arm in offline.values())


def test_invalid_option_stays_in_denominator_and_p95_uses_nearest_rank(example):
    questions, rows = example
    corpus, ledger = [], []
    for i in range(5):
        corpus.extend(dict(q, id=f"{i}-{q['id']}") for q in questions)
        for r in rows:
            ledger.append(dict(r, id=f"{i}-{r['id']}", latency_ms=1+i*4+int(r["id"])))
    ledger[0].update(prediction="", output_tokens=0)
    arm = score(ledger, corpus)["arms"]["fast"]
    assert arm["n"] == 20 and arm["correct"] == 4 and arm["invalid"] == 1
    assert arm["p95_latency_ms"] == 19 and arm["p50_latency_ms"] == 10.5


@pytest.mark.parametrize("update", [
    {"id": "unknown"}, {"group": "other"}, {"domain": "high_school"}, {"arm": "other"},
    {"mode": "think"}, {"input_tokens": False}, {"output_tokens": -1}, {"output_tokens": 0},
    {"latency_ms": 41}, {"latency_ms": -1}, {"latency_ms": float("nan")}, {"batch": ""},
    {"batch_ms": 42}, {"batch_ms": float("inf")}, {"prediction": "A/B"}, {"capped": 1},
])
def test_invalid_rows_fail_closed(example, update):
    corpus, rows = example
    rows[0].update(update)
    with pytest.raises(ValueError):
        score(rows, corpus)


def test_duplicate_missing_or_mispriced_tool_rows_rejected(example):
    corpus, rows = example
    for bad in [rows + [rows[0]], rows[:-1], rows[:-1] + [dict(rows[-1], output_tokens=1)]]:
        with pytest.raises(ValueError):
            score(bad, corpus)


def test_check_mode_detects_changed_measurements_without_overwriting(example, tmp_path, monkeypatch):
    corpus, rows = example
    for name, records in [("keys", corpus), ("test_predictions", rows)]:
        (tmp_path/f"{name}.jsonl").write_text("".join(json.dumps(r)+"\n" for r in records), encoding="utf8")
    argv = ["report", "--out", str(tmp_path), "--corpus", str(tmp_path/"keys.jsonl")]
    monkeypatch.setattr(sys, "argv", argv)
    main()
    argv.append("--check")
    main()
    target = tmp_path/"test_scores.json"
    target.write_text("{}", encoding="utf8")
    with pytest.raises(SystemExit, match="Scores differ"):
        main()
    assert target.read_text(encoding="utf8") == "{}"


def test_chinese_report_and_readme_are_derived_from_scores(example):
    from benchmarks.v4.analysis import DOMAINS, overview, render, update_readme
    questions, rows = example
    for index, subject in enumerate(DOMAINS):
        questions[index]["domain"] = subject
        for r in rows:
            if r["id"] == str(index):
                r["domain"] = subject
    scores = score(rows, questions)
    cal = dict(policy=dict(threshold=.25, fit_n=2, intercept=0, features=["a"], weights=[1]),
               selected=dict(mean_output_tokens=1), nested=dict(correct=2, accuracy=.5),
               n=4, families=2, sweep=[dict(feasible=True)], references=dict(think=dict(mean_output_tokens=4)),
               calibration_token_cap=8, refit=dict(mean_output_tokens=1))
    meta = dict(environment=dict(device="Test", backend="cuda", slots=2, build="test", driver="test"),
                peak_memory_bytes=42, n_predictions=len(rows))
    text = render(scores, cal, meta, meta)
    assert "75.00%" in text and "0.25" in text and "DO_NOT_PUBLISH" not in text
    summary = overview(scores, cal)
    doc = update_readme("## MathTutor Bench V3", summary)
    assert update_readme(doc, summary) == doc and doc.count("## MathTutor Bench V3") == 1
    current = update_readme("## Hugging Face 数据集\n\n## 评测结果\n\n## 高中数学工作台", summary)
    assert "MathTutor Bench" not in current
    assert current.index("## 评测结果") < current.index("| 关闭思考 | 25.00% |") < current.index("## 高中数学工作台")
    assert "| 全量思考 | 50.00% |" in current and "| 自适应推理 | 75.00% |" in current
    assert update_readme(current, summary) == current
