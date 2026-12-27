"""Match every frozen id, count every attempted item, release no third-party text or keys."""
from collections import defaultdict
import json
from pathlib import Path
import random

from benchmarks.highschool.compare import digest, numeric
from benchmarks.v3.dialogues import items
from benchmarks.v3.freeze import ROOT

OUT = Path("docs/eval/v3")


def load(name):
    return json.loads((ROOT/name).read_text(encoding="utf8"))


def save(name, data):
    (OUT/name).write_text(json.dumps(data, indent=2, ensure_ascii=False)+"\n", encoding="utf8")


def paired(pairs):
    """Percentage point difference. Resample entire families/problems, paired within item."""
    groups = defaultdict(list)
    for g, a, b in pairs:
        groups[g].append(int(a)-int(b))
    clusters = [(sum(v), len(v)) for v in groups.values()]
    rng = random.Random(0)
    draws = []
    for _ in range(10000):
        sample = rng.choices(clusters, k=len(clusters))
        draws.append(100*sum(x for x, _ in sample)/sum(n for _, n in sample))
    draws.sort()
    return dict(groups=len(groups), n=len(pairs),
                delta_pp=round(100*sum(x for x,_ in clusters)/len(pairs), 2),
                ci95_pp=[round(draws[249],2), round(draws[9749],2)],
                wins=sum(a and not b for _, a, b in pairs), losses=sum(b and not a for _, a, b in pairs))


def read(name, keys):
    rows = [json.loads(line) for line in (ROOT/(name+".jsonl")).read_text(encoding="utf8").splitlines()]
    indexed = {r["id"]:r for r in rows}
    if set(indexed) != set(keys) or len(indexed) != len(rows):
        raise ValueError(f"Missing, extra, or duplicate attempts for {name}")
    return indexed


def metric(rows):
    total = len(rows)
    result = dict(n=total, correct=sum(r["ok"] for r in rows),
                  invalid=sum(not r["valid"] for r in rows),
                  model_calls=sum(r["calls"] for r in rows))
    result["accuracy"] = round(result["correct"]/total, 6)
    if rows[0]["task"] in ("controls", "steps"):
        correct = [r for r in rows if r["negative"]]
        wrong = [r for r in rows if not r["negative"]]
        result.update(clean_n=len(correct), wrong_n=len(wrong), exact_line=sum(r["ok"] for r in wrong),
                      false_positive=sum(r["positive"] for r in correct),
                      invalid_on_clean=sum(not r["valid"] for r in correct),
                      any_error_detected=sum(r["positive"] for r in wrong))
    return result


def summarize(rows, arms, reference):
    by_arm = {arm:[r for r in rows if r["system"]==arm] for arm in arms}
    totals = {arm:metric(rr) for arm,rr in by_arm.items()}
    target = {r["id"]:r for r in by_arm["v3"]}
    sources = {r["id"]:r for r in by_arm[reference]}
    assert target.keys() == sources.keys()
    compare = paired([(r["group"],r["ok"],sources[k]["ok"]) for k,r in target.items()])
    return dict(arms=totals, reference=reference, v3_minus_reference=compare)


def bank_scores():
    tasks, gold = load("bank.json"), load("bank.keys")
    ids = {t["id"] for t in tasks}
    sub = {t["id"] for t in load("paired.json")}
    assert len(ids) == len(tasks) == 1152 and len(sub) == 96 and sub < ids and set(gold) == ids
    raw = {arm: read(name, sub if arm=="deep" else ids) for arm,name in
           [("qwen","bank-qwen"),("v3","bank-replay"),("deep","paired-deep"),("solver","bank-solver")]}
    evidence = []
    for t in tasks:
        k = t["id"]
        for arm in ("qwen","v3","deep"):
            if k not in raw[arm]:
                continue
            r = raw[arm][k]
            assert r["input_hash"] == digest(t["text"]) and len(r["calls"]) <= 1
            if arm == "v3":
                decision = raw["solver"][k]["response"]
                assert r["response"] == (decision or raw["qwen"][k]["response"])
                assert bool(decision) == (len(r["calls"]) == 0)
            if arm == "deep" and r["status"]=="COMPLETED":
                call, = r["calls"]
                assert call["calls"]==1 and call["tool_steps"]==0 and not call["tools"]
            valid = r["status"]=="COMPLETED" and r["response"] in list("ABCD")
            evidence.append(dict(id=k,task=t["task"],group=t["group"],paired=k in sub,system=arm,
                                 prediction=r["response"],ok=valid and r["response"]==gold[k],valid=valid,
                                 calls=len(r["calls"]),status=r["status"]))
    save_lines("bank_predictions.jsonl", evidence)
    result = {}
    for name, data, arms, ref in [("test", [r for r in evidence if r["system"]!="deep"], ["qwen","v3"], "qwen"),
                                  ("paired", [r for r in evidence if r["paired"]], ["qwen","deep","v3"], "deep")]:
        result[name] = {"overall":summarize(data,arms,ref)}
        for domain in sorted({t["task"] for t in tasks}):
            result[name][domain] = summarize([r for r in data if r["task"]==domain],arms,ref)
    local = [r for r in evidence if r["system"]=="v3" and not r["calls"]]
    result["tool_hits"] = metric(local)
    save("bank_scores.json",result)
    return result


def save_lines(name, records):
    (OUT/name).write_text("".join(json.dumps(row,ensure_ascii=False,separators=(",",":"))+"\n"
                                 for row in records),encoding="utf8")


def external_scores():
    tasks, gold = load("external.json"), load("external.keys")
    assert len(tasks) == len(gold) == 244
    step = {t["id"] for t in tasks if t["task"]=="steps"}
    raw = {"qwen":read("external-qwen", gold), "v2":read("external-v2", gold),
           "v3":{**read("external-replay",set(gold)-step), **read("steps-v3",step)}}
    controls = load("controls.json")
    raw["v3"].update(read("controls-v3", load("controls.keys")))
    gold.update(load("controls.keys"))
    evidence = []
    for t in tasks+controls:
        key = t["id"]
        for arm, records in raw.items():
            if key not in records:
                continue
            r = records[key]
            assert r["input_hash"] == digest(t["text"]) and len(r["calls"]) <= 1
            is_step = t["task"] == "steps"
            valid = r["status"]=="COMPLETED" and r["response"] in list("0123456789" if is_step else "ABCD")
            e = dict(id=key, task="controls" if is_step and key not in step else t["task"], group=t["group"],
                     system=arm, ok=valid and r["response"]==gold[key], valid=valid, status=r["status"],
                     calls=len(r["calls"]))
            if is_step:
                e.update(negative=gold[key]=="0", positive=valid and r["response"]!="0")
            evidence.append(e)
    save_lines("external_flags.jsonl", evidence)
    result = {task:summarize([r for r in evidence if r["task"]==task],["qwen","v2","v3"],"v2")
              for task in ("exam","exam_dev","steps")}
    result["controls"] = metric([r for r in evidence if r["task"]=="controls"])
    save("external_scores.json", result)
    return result


def corrections():
    cases = {q["id"]:q for q in items()}
    result, public = {}, []
    for arm in ["v2", "v3"]:
        data = read("correction-"+arm,cases)
        for key,r in data.items():
            assert len(r["rounds"]) <= 5
            case = cases[key]
            q = numeric(case["answer"])
            attempts = [case["initial"]] + [t["next_student_raw"] for t in r["rounds"] if "next_student_raw" in t]
            fixed = r["status"] == "completed" and r["correct"]
            if fixed:
                assert numeric(attempts[-1]) == q and r["k"] == len(attempts)
            hints = [t["response"] for t,x in zip(r["rounds"],attempts) if numeric(x)!=q]
            qualified = fixed and r.get("qualified",False)
            public.append(dict(system=arm,id=key,group=case["group"],status=r["status"],error=r.get("error"),
                               rounds=len(r["rounds"]),correct=fixed,qualified=qualified,
                               overhint=fixed and r.get("overhint"),fei=r["fei"] if qualified else 0,
                               repeated=len(set(hints))!=len(hints),teacher_hints=len(hints),
                               calls=len(r["calls"]), transcript_sha256=digest(r["rounds"])))
        subset = [r for r in public if r["system"]==arm]
        result[arm] = dict(n=len(subset),correct=sum(r["correct"] for r in subset),
                           qualified=sum(r["qualified"] for r in subset),
                           overhint=sum(bool(r["overhint"]) for r in subset),
                           ecr_at_5=round(sum(r["qualified"] for r in subset)/len(subset),6),
                           fei=round(sum(r["fei"] for r in subset)/len(subset),6),
                           repeated_sessions=sum(r["repeated"] for r in subset),
                           failures=sum(r["status"]!="completed" for r in subset))
    save_lines("correction_flags.jsonl", public)
    save("correction_scores.json",result)
    return result


if __name__ == "__main__":
    import sys
    for name in sys.argv[1:] or ["bank", "external", "correction"]:
        result = {"bank":bank_scores, "external":external_scores, "correction":corrections}[name]()
        print(name,result.get("test",{}).get("overall",result))
