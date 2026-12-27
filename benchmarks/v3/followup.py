"""Follow-up after observing the initial simulated learners. Never pool cohorts."""
import argparse
import json
import os
from pathlib import Path

from benchmarks.highschool import compare
from benchmarks.highschool.v2_external import MODEL, REVISION
from benchmarks.v3.dialogues import items
from benchmarks.v3.freeze import ROOT
from benchmarks.v3.score import save, save_lines


def fresh():
    def case(group, n, text, expected, initial):
        assert expected != initial
        return dict(id=f"new-{group}-{n}", group=group, text=text, answer=str(expected), initial=str(initial))
    for i,(a,r,c) in enumerate([(1,5,3),(2,1,14),(4,2,6),(4,1,3),(1,3,10),(3,3,2)]):
        p = f"{a if a != 1 else ''}x³−{3*a*r*r}x+{c}"
        yield case("cubic",i,f"函数 f(x)={p} 在实数集上，求极大值与极小值之差。",4*a*r**3,2*r)
    for i,(a,b,c,d) in enumerate([(2,4,4,6),(3,6,6,9),(6,9,2,11),(4,8,8,12),(6,6,17,19),(6,10,15,19)]):
        assert a*a+b*b+c*c == d*d
        yield case("space",i,f"长方体 ABCD-A₁B₁C₁D₁ 中，AB={a}，BC={b}，AA₁={c}，求空间对角线 AC₁ 的长度。",d,a+b+c)
    for i,(a,b,c,x) in enumerate([(3,1,2,3),(4,3,2,2),(2,3,3,3),(1,5,2,2),(3,4,4,1),(4,2,1,2)]):
        yield case("slope",i,f"曲线 y=({a}x+{b})(x²−{c}) 在 x={x} 处的切线斜率是多少？",
                   a*(x*x-c)+(a*x+b)*2*x, (a*x+b)*2*x)


def run(cohort):
    import mathtutor
    os.environ["MATHTUTOR_DISABLE_BANK_LOOKUP"]="1"
    product = Path(mathtutor.__file__).resolve().parents[2]
    config = dict(task="correction",model=MODEL,timeout=100,max_tokens=128,simulate=False,
                  student_numeric=True,base_url="http://127.0.0.1:18767/v1")
    rows = list(fresh() if cohort == "fresh" else items())
    assert len(rows) == len(set(q["text"] for q in rows)) == 18
    manifest = dict(source=compare.source_hash(product), inputs=compare.digest(rows),
                    revision=REVISION, script=compare.digest(Path(__file__).read_bytes()), **config)
    log = ROOT/f"followup-{cohort}.jsonl"
    meta = log.with_suffix(".manifest")
    if meta.exists() and json.loads(meta.read_text()) != manifest:
        raise ValueError("Follow-up fingerprint changed")
    meta.write_text(json.dumps(manifest,indent=2)+"\n")
    done = {json.loads(line)["id"] for line in log.read_text(encoding="utf8").splitlines()} if log.exists() else set()
    with log.open("a",encoding="utf8") as f:
        for q in rows:
            if q["id"] in done:
                continue
            r = compare.interaction(q, "v3", config)
            print(json.dumps(r,ensure_ascii=False),file=f,flush=True)
            print(q["id"],r["status"],len(r["rounds"]),r.get("error",""),flush=True)
    attempts = [json.loads(line) for line in log.read_text(encoding="utf8").splitlines()]
    assert len(attempts) == 18 and {r["id"] for r in attempts}=={q["id"] for q in rows}
    details=[]
    for r in attempts:
        hints=[t["response"] for t in r["rounds"] if "next_student_raw" in t]
        success=r["status"]=="completed" and r["correct"]
        details.append(dict(id=r["id"],group=r["group"],completed=r["status"]=="completed",correct=success,
                            qualified=success and r["qualified"],overhint=success and bool(r.get("overhint")),
                            repeated=len(set(hints))<len(hints),rounds=len(r["rounds"]),
                            fei=r["fei"] if success else 0,transcript_sha256=compare.digest(r["rounds"])))
    summary = {k:sum(row[k] for row in details) for k in ["completed","correct","qualified","overhint","repeated"]}
    summary.update(n=len(details),ecr_at_5=round(summary["qualified"]/len(details),6),
                   fei=round(sum(row["fei"] for row in details)/len(details),6))
    save_lines("followup_"+cohort+".jsonl",details)
    save("followup_"+cohort+".json",dict(summary=summary,manifest=manifest))
    print(summary)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("cohort",choices=["fresh","development"])
    run(parser.parse_args().cohort)
