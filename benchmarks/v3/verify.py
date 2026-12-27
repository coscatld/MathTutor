"""Verify the published scores offline from the redacted per-item ledgers."""
import json
from collections import Counter
from pathlib import Path

from benchmarks.v3.score import OUT, metric, summarize


def rows(stem):
    return [json.loads(line) for line in (OUT/(stem+".jsonl")).read_text(encoding="utf8").splitlines()]


def read(stem):
    return json.loads((OUT/(stem+".json")).read_text(encoding="utf8"))


def verify_choices():
    scores = read("bank_scores")
    attempts = rows("bank_predictions")
    assert len(attempts)==2*1152+96
    assert len({(r["system"],r["id"]) for r in attempts}) == len(attempts)
    assert all(r["calls"] in (0,1) for r in attempts)
    paired_ids={r["id"] for r in attempts if r["system"]=="deep"}
    assert len(paired_ids)==96
    assert all((r["id"] in paired_ids)==r["paired"] for r in attempts)
    for part,n,arms,ref in [("test",1152,["qwen","v3"],"qwen"),("paired",96,["qwen","deep","v3"],"deep")]:
        subset=[r for r in attempts if r["system"] in arms and (part=="test" or r["paired"])]
        assert len(subset)==n*len(arms)
        assert len({r["id"] for r in subset})==n
        assert set(Counter((r["group"],r["system"]) for r in subset).values())=={n//12}
        assert set(Counter((r["task"],r["system"]) for r in subset).values())=={n//4}
        for domain in ["overall","high_school","calculus","linear_algebra","statistics"]:
            group=[r for r in subset if domain=="overall" or r["task"]==domain]
            assert summarize(group,arms,ref)==scores[part][domain]
    direct=[r for r in attempts if r["system"]=="v3" and not r["calls"]]
    assert metric(direct)==scores["tool_hits"]
    base={r["id"]:r for r in attempts if r["system"]=="qwen"}
    for r in attempts:
        if r["system"]=="v3" and r["calls"]:
            assert r["prediction"] == base[r["id"]]["prediction"]
            assert r["ok"] == base[r["id"]]["ok"]


def verify_external():
    scores = read("external_scores")
    attempts = rows("external_flags")
    assert len(attempts)==3*244+180
    assert len({(r["system"],r["id"]) for r in attempts}) == len(attempts)
    for task,n in [("exam",96),("exam_dev",20),("steps",128),("controls",180)]:
        group=[r for r in attempts if r["task"]==task]
        assert len({r["id"] for r in group})==n
        if task=="controls":
            assert metric(group)==scores["controls"]
        else:
            assert summarize(group,["qwen","v2","v3"],"v2")==scores[task]
        if task in ("steps","controls"):
            pairs=Counter((r["group"],r["negative"],r["system"]) for r in group)
            assert len(pairs)==len(group) and len({r["group"] for r in group})==n//2
            assert all(count==1 for count in pairs.values())


def verify_dialogues():
    for arm in ["v2","v3","development","fresh"]:
        if arm in ("v2","v3"):
            cohort=[r for r in rows("correction_flags") if r["system"]==arm]
            score=read("correction_scores")[arm]
        else:
            cohort=rows("followup_"+arm)
            score=read("followup_"+arm)["summary"]
        assert len(cohort)==len({r["id"] for r in cohort})==score["n"]==18
        for k in ("correct","qualified","overhint"):
            assert sum(bool(r[k]) for r in cohort)==score[k]
        assert sum(bool(r["repeated"]) for r in cohort)==score.get("repeated_sessions",score.get("repeated"))
        assert round(sum(r["qualified"] for r in cohort)/18,6)==score["ecr_at_5"]
        assert all(0<=r["rounds"]<=5 and (not r["qualified"] or
                   (r["correct"] and not r["overhint"] and r["fei"] == 1/(r["rounds"]-1))) for r in cohort)
        assert round(sum(r["fei"] for r in cohort)/18,6)==score["fei"]


def verify_reasoning():
    truth = {row["id"]:row for row in rows("bank_predictions") if row["paired"] and row["system"]=="v3"}
    strict = {}
    for stage in ("reason","format"):
        data = rows(stage+"_predictions")
        stats = read(stage+"_scores")
        assert len(data)==len({(r["id"],r["system"]) for r in data})==3*96
        for arm in ("qwen","deep","v3"):
            sub = [r for r in data if r["system"] == arm]
            assert {r["id"] for r in sub} == set(truth)
            for k,v in metric(sub).items():
                assert v == stats["arms"][arm][k]
            for row in sub:
                key = (row["id"],arm)
                assert not row["capped"] or not row["valid"]
                if stage == "reason":
                    strict[key] = row
                elif strict[key]["valid"]:
                    assert (row["prediction"], row["ok"]) == (strict[key]["prediction"],strict[key]["ok"])
                if arm=="v3" and row["calls"]==0:
                    assert truth[row["id"]]["prediction"] == row["prediction"]
        assert summarize(data,["qwen","deep","v3"],"qwen")["v3_minus_reference"]==stats["v3_minus_reference"]



def verify_full_reasoning():
    from benchmarks.highschool.compare import digest
    from benchmarks.v3.bank.build import assemble
    from benchmarks.v3.freeze import prompt
    from benchmarks.v3.full_reason import BUDGET
    from benchmarks.v3.full_score import aggregate

    data = rows("full_reason_predictions")
    corpus = {q["id"]: q for q in assemble()["test"]}
    scores = read("full_reason_scores")
    assert scores["manifest"]["code"] == digest(Path(__file__).with_name("full_reason.py").read_text(encoding="utf8").encode())
    assert scores["manifest"]["reused"] == 96 and scores["manifest"]["additional"] == 1056
    assert scores["manifest"]["max_tokens"] == BUDGET
    assert scores["manifest"]["data"] == digest([
        dict(id=r["id"], group=r["group"], task=r["task"], text=prompt(corpus[r["id"]]))
        for r in data
    ])
    solvers = {r["id"]: r for r in rows("bank_predictions") if r["system"] == "v3"}
    original = {r["id"]: r for r in rows("reason_predictions") if r["system"] == "qwen"}
    explicit = {r["id"]: r for r in rows("format_predictions") if r["system"] == "qwen"}
    for r in data:
        k = r["id"]
        assert (r["group"], r["task"]) == (corpus[k]["family"], corpus[k]["domain"])
        solver = solvers[k]
        assert r["tool"] == ("" if solver["calls"] else solver["prediction"])
        assert 0 <= r["tokens"] <= BUDGET and r["capped"] == (r["tokens"] == BUDGET)
        assert not r["capped"] or not (r["strict"] or r["explicit"])
        assert r["explicit"] in ("", "A", "B", "C", "D") and r["strict"] in ("", r["explicit"])
        assert solver["paired"] == (k in original)
        if k in original:
            assert r["strict"] == original[k]["prediction"] and r["explicit"] == explicit[k]["prediction"]
            assert all(r[field] == original[k][field] for field in ("tokens", "output_sha", "capped"))
    computed = aggregate(data, {k:q["answer"] for k,q in corpus.items()}, original)
    assert computed == {k:scores[k] for k in ("test", "strict", "additional")}


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    verify_choices()
    verify_external()
    verify_reasoning()
    verify_full_reasoning()
    verify_dialogues()
    print("Verified paired counts, intervals, first-error metrics and simulated correction scores.")
