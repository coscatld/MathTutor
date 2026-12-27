"""Adapted V2 numeric correction probes. The grading key never enters the student history."""
import argparse
import json
import os
from pathlib import Path

from benchmarks.highschool import compare
from benchmarks.highschool.v2_external import MODEL, REVISION
from benchmarks.v3.freeze import ROOT


def items():
    def case(group, n, text, expected, initial):
        assert expected != initial
        return dict(id=f"{group}-{n}", group=group, text=text, answer=str(expected), initial=str(initial))
    for i, (a, r, c) in enumerate([(1, 1, 9), (1, 4, 6), (2, 2, 5), (3, 1, 7), (2, 3, 8), (3, 2, 13)]):
        lhs = f"{a if a != 1 else ''}x³−{3*a*r*r}x+{c}"
        yield case("cubic", i, f"讨论函数 f(x)={lhs} 在实数范围内的极值，求极大值与极小值的差。",
                   4*a*r**3, 2*a*r**3)
    for i, (a,b,c,d) in enumerate([(1,2,2,3), (2,3,6,7), (4,4,7,9), (2,6,9,11), (4,8,19,21), (8,9,12,17)]):
        assert a*a+b*b+c*c == d*d
        yield case("space", i, f"长方体 ABCD-A₁B₁C₁D₁ 中，AB={a}，AD={b}，AA₁={c}，求空间对角线 AC₁ 的长度。",
                   d, a+b+c)
    for i, (a,b,c,x) in enumerate([(2,3,1,2), (3,2,4,3), (4,1,2,2), (2,2,3,1), (5,1,4,2), (2,4,2,3)]):
        yield case("slope", i, f"曲线 f(x)=({a}x+{b})(x²−{c}) 在 x={x} 处的切线斜率是多少？",
                   3*a*x*x+2*b*x-a*c, (a*x+b)*(x*x-c))


def run(arm):
    import mathtutor
    os.environ["MATHTUTOR_DISABLE_BANK_LOOKUP"] = "1"
    product = Path(mathtutor.__file__).resolve().parents[2]
    assert product == ((ROOT/"v2").resolve() if arm == "v2" else Path.cwd())
    config = dict(task="correction", model=MODEL, timeout=100, max_tokens=128, simulate=False,
                  student_numeric=True, base_url="http://127.0.0.1:18767/v1")
    cases = list(items())
    assert len(cases) == len(set(q["text"] for q in cases)) == 18
    manifest = dict(product=compare.source_hash(product), cases=compare.digest(cases), revision=REVISION,
                    code={name:compare.digest(Path(name).read_bytes()) for name in
                          ("benchmarks/v3/dialogues.py", "benchmarks/v3/serve.py", "benchmarks/highschool/compare.py")},
                    **config)
    log = ROOT/f"correction-{arm}.jsonl"
    meta = log.with_suffix(".manifest")
    if meta.exists() and json.loads(meta.read_text()) != manifest:
        raise ValueError("Run inputs changed")
    meta.write_text(json.dumps(manifest, indent=2)+"\n")
    done = {json.loads(line)["id"] for line in log.read_text(encoding="utf8").splitlines()} if log.exists() else set()
    with log.open("a", encoding="utf8") as stream:
        for q in cases:
            if q["id"] in done:
                continue
            row = compare.interaction(q, arm, config)
            print(json.dumps(row, ensure_ascii=False), file=stream, flush=True)
            print(row["id"], row["status"], len(row["rounds"]), row.get("error",""), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("arm", choices=["v2", "v3"])
    run(parser.parse_args().arm)
