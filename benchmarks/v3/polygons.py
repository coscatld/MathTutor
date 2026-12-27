"""Supplementary local tool audit. No model, no retuning on the remaining forty."""
from pathlib import Path
import sys

import duckdb

from benchmarks.highschool.compare import digest
from benchmarks.v3.livebench_spatial import INSTALL, COUNT, DATA, JUDGE, sha, verify_files
from benchmarks.v3.score import save


def main():
    from mathtutor.application import polygon_cuts
    verify_files()
    rows = duckdb.execute("SELECT question_id, turns FROM read_parquet(?) WHERE task='spatial'",
                          [str(INSTALL/"livebench.parquet")]).fetchall()
    tasks = sorted([(sha(key), turns[0]) for key,turns in rows])
    assert len(tasks) == len({k for k,_ in tasks}) == 50
    predictions = [polygon_cuts.polygon_reply(text) for _,text in tasks]
    sys.path.insert(0, str(INSTALL))
    from livebench.judges.v1 import common
    from livebench.judges.v1.reasoning.spatial import utils
    assert all(Path(m.__file__).resolve().is_relative_to(INSTALL) for m in [common,utils])
    gold = {sha(k):v for k,v in duckdb.execute(
        "SELECT question_id, ground_truth FROM read_parquet(?) WHERE task='spatial'",
        [str(INSTALL/"livebench.parquet")]).fetchall()}
    results = []
    for i,((k,text),answer) in enumerate(zip(tasks,predictions)):
        correct = False
        if answer:
            score,status = common.score_answer("spatial",dict(task="spatial",ground_truth=gold[k],turns=[""]),answer,None)
            if status == "eval_error":
                raise ValueError(k)
            correct = bool(score)
        results.append(dict(id=k,stage="diagnostic" if i<COUNT else "remaining",input_sha256=sha(text),
                            response_sha256=sha(answer or ""),attempted=answer is not None,correct=correct))
    summary = {}
    for stage in ["diagnostic","remaining"]:
        section = [r for r in results if r["stage"]==stage]
        summary[stage] = dict(n=len(section),answered=sum(r["attempted"] for r in section),
                              correct=sum(r["correct"] for r in section))
    print(summary)
    save("polygon_audit.json", dict(summary=summary,data=DATA,judge=JUDGE,model_calls=0,
                                    code=digest(Path(polygon_cuts.__file__).read_bytes()),records=results))


if __name__ == "__main__":
    main()
