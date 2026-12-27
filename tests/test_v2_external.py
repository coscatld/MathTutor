"""Synthetic controls for the public, adapted text-only probes."""

import json

import pytest

from benchmarks.highschool import v2_external as probe
from benchmarks.highschool import v2_external_score as score
from benchmarks.highschool.compare import digest
from benchmarks.highschool.v2_external_data import EXAM, STEPS, group


def sample(qid, task="steps", split="dev", family="p"):
    return dict(id=qid, text="private-prompt-"+qid, split=split, task=task, group=family)


def observation(item, value, status="COMPLETED", system="M"):
    return {**{k: v for k, v in item.items() if k != "text"},
            "system": system, "status": status, "response": value, "compat": value,
            "input_hash": digest(item["text"]), "full_seconds": 1.5, "calls": []}


def test_records_exclude_private_text_targets_and_predicted_answers():
    item = sample("1")
    row = score.score_row(item, observation(item, "5"), 5, "M")
    result = score.public_row(row)
    assert result["correct"]
    assert {"text", "target", "response", "compat", "answer"}.isdisjoint(result)
    assert item["text"] not in json.dumps(result)


def test_blocked_output_is_not_a_correct_step_zero():
    ok, wrong = sample("a"), sample("b")
    labels = {"a": 0, "b": 3}
    rows = [score.score_row(ok, observation(ok, "", "ToolError"), 0, "M"),
            score.score_row(wrong, observation(wrong, "3"), 3, "M")]
    metrics = score.metrics(rows, labels)
    assert (metrics["n"], metrics["hits"], metrics["attempted"]) == (2, 1, 1)
    assert metrics["compat"]["f1_micro"] == 1
    assert metrics["strict"]["first_error"] == [1, 1]
    assert metrics["strict"]["unparsable"] == 1
    assert metrics["outcomes"] == {"hit": 1, "failed": 1}


@pytest.mark.parametrize("response,status,reason", [("B", "COMPLETED", "wrong"), ("D", "COMPLETED", "hit"),
                                                     ("D", "PARTIAL", "failed"), ("A.", "COMPLETED", "unparseable")])
def test_choice_grammar_and_status(response, status, reason):
    item = sample("q", "solid")
    assert score.score_row(item, observation(item, response, status), "D", "M")["reason"] == reason


def test_no_cross_group_duplicates_and_fixed_sizes(tmp_path):
    assert len(set(q for rows in EXAM.values() for q in rows)) == 24
    assert len(set(STEPS)) == 14
    assert group("Same  Q!") == group("same q")
    with pytest.raises(ValueError, match="partition"):
        score.load_rows([sample("x"), sample("y", split="holdout")], {"x": 0, "y": 1}, tmp_path)


def test_incomplete_log_and_source_conflict_are_rejected(tmp_path):
    item = sample("one", "solid")
    bad = observation(item, "A", system="B0")
    bad["input_hash"] = "unrelated"
    with pytest.raises(ValueError, match="source"):
        score.score_row(item, bad, "A", "B0")
    (tmp_path / "B0-dev.json").write_text(json.dumps(dict(product="b0", data=digest([item]))), encoding="utf-8")
    (tmp_path / "B0-dev.jsonl").write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="Missing"):
        score.load_rows([item], {"one": "C"}, tmp_path)


def test_worker_passes_only_task_text_to_teacher(monkeypatch):
    from contextlib import contextmanager

    @contextmanager
    def teacher(system, model):
        assert system == "B1"
        assert model.remaining == 1
        assert model.config["alphabet"] == "0123456789"

        def reply(text):
            assert text == "private-prompt-x"
            return "Not a number", "COMPLETED"

        yield reply

    monkeypatch.setattr(probe.compare, "teacher", teacher)
    out = probe.classify(sample("x"), "B1")
    assert not out["response"] and out["compat"] == ""
    assert "private-prompt" not in json.dumps(out)


def test_public_audit_recomputes_rates_and_paired_scores(tmp_path):
    summary, records = {}, []
    for split in score.SPLITS:
        items = [sample(split+task, task=task, split=split, family=split+task)
                 for task in ("derivative", "solid", "steps")]
        labels = {item["id"]: 1 if item["task"] == "steps" else "A" for item in items}
        rows = []
        for item in items:
            for system in score.SYSTEMS:
                label = labels[item["id"]]
                log = observation(item, str(label), system=system)
                log["calls"] = [{"prompt": "not for publication", "input_tokens": 3, "output_tokens": 1}]
                rows.append(score.score_row(item, log, label, system))
        summary[split] = score.compare_split(rows, labels)
        records.extend(map(score.public_row, rows))
    score.write(tmp_path/"summary.json", summary)
    evidence = tmp_path/"outcomes.jsonl"
    evidence.write_text("".join(json.dumps(row)+"\n" for row in records), encoding="utf-8")
    assert "not for publication" not in evidence.read_text(encoding="utf-8")
    assert score.audit_public(tmp_path) == len(records)
    summary["dev"]["exam"]["B1"]["hits"] += 1
    score.write(tmp_path/"summary.json", summary)
    with pytest.raises(ValueError, match="disagree"):
        score.audit_public(tmp_path)
    evidence.write_text(evidence.read_text(encoding="utf-8")+json.dumps(records[0])+"\n", encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate"):
        score.audit_public(tmp_path)


def test_exposure_audit_matches_attempt_names_and_both_product_snapshots(tmp_path):
    from benchmarks.highschool import v2_external_exposure as exposure

    (tmp_path/"public").mkdir()
    archive = tmp_path/"full_20261016"
    (archive/"attempts").mkdir(parents=True)
    (tmp_path/"src").mkdir()
    (tmp_path/"src"/"demo.json").write_text('{"prompt":"The problem"}', encoding="utf-8")
    g = group("the Problem")
    score.write(tmp_path/"public"/"dev.json", [])
    score.write(tmp_path/"public"/"test.json", [{"group": g}])
    score.write(archive/"exposure_manifest.json", {"records": [{"id": "MTB-mistake_location-1", "group": g}]})
    (archive/"attempts"/"MTB-mistake_location-1.json").touch()
    q = dict(sample("test", family=g), text="The problem!\nStep 1 - ...")
    report = exposure.audit([q], tmp_path, tmp_path, tmp_path)
    assert set(report["groups"][0]["prior"]) == {"legacy", "task", "location", "B0", "M"}
    assert "the problem" not in json.dumps(report).lower()


def test_public_calculus_annotations_are_label_free_and_regressions_stay_separate():
    from benchmarks.highschool import v2_external_review as review

    payload = score.read(score.HERE.parents[1]/"docs"/"eval"/"v2"/"external"/"calculus.json")
    assert payload["raw"] == 101 and payload["unique"] == 100
    assert sum(payload["tags"].values()) == payload["unique"]
    assert {r["id"] for r in payload["rows"] if r["route_regression"]} == review.REGRESSION
    for row in payload["rows"]:
        assert not ({"question", "answer", "target", "prediction"} & row.keys())
        if row["quarantine"] or row["route_regression"]:
            assert not row["model_group"]


def test_incomplete_development_blocks_holdout_without_inference(tmp_path, monkeypatch):
    from benchmarks.highschool import v2_external_run as runner
    from types import SimpleNamespace

    (tmp_path/"private").mkdir()
    score.write(tmp_path/"private"/"inputs.json", [sample("1"), sample("2", split="holdout", family="b")])
    monkeypatch.setattr(runner.httpx, "get", lambda *a, **kw: SimpleNamespace(status_code=405))
    monkeypatch.setattr(runner.subprocess, "run", lambda *a, **kw: pytest.fail("Issued a model command"))
    with pytest.raises(ValueError, match="Incomplete B0-dev"):
        runner.run(tmp_path, "holdout", tmp_path/"report")


def test_recorded_model_output_is_unavailable_after_prompt_change():
    import asyncio
    from benchmarks.highschool.v2_external_replay import Replay

    original = [{"role": "user", "content": "first"}]
    call = dict(messages_sha256=digest(original), text="B", output_tokens=1)
    config = dict(model="Qwen3-4B", expected=[call])
    replay = Replay(config, [])
    replay.remaining = 1
    with pytest.raises(ValueError, match="prompt"):
        asyncio.run(replay.ask([{"role": "user", "content": "second"}]))
    assert replay.calls != [call]
    aligned = Replay(config, [])
    aligned.remaining = 1
    assert asyncio.run(aligned.ask(original)) == "B"
    with pytest.raises(ValueError, match="sequence"):
        asyncio.run(aligned.ask(original))


def test_tool_control_preserves_original_prompt_and_has_no_key():
    from benchmarks.highschool.v2_external_tools import augment

    item = sample("x", task="solid")
    unchanged, used = augment(item, lambda question, request, mode: None)
    assert not used and unchanged == item

    def tool(question, request, mode):
        assert question == request == item["text"]
        assert mode == "solution"
        return "tool observation"

    changed, used = augment(item, tool)
    assert used and changed.keys() == item.keys()
    assert "tool observation" in changed["text"] and changed["text"].endswith(item["text"])
    assert "tool observation" not in item["text"]
