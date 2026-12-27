"""Check that the later geometry/tutoring changes leave frozen classification routes intact."""
from pathlib import Path
import json

from benchmarks.highschool.compare import digest, source_hash
from benchmarks.v3.freeze import ROOT
from benchmarks.v3.score import load, save
from mathtutor.application.choice_math import solve_choice, is_choice_request
from mathtutor.application.polygon_cuts import polygon_reply
from mathtutor.application.v3_pedagogy import review_steps


def verify():
    signed = {}
    for name in ("bank", "external", "controls"):
        records = load(name+".json")
        answer = []
        for q in records:
            text = q["text"]
            assert polygon_reply(text) is None
            if q["task"] == "steps":
                review = review_steps(text)
                assert review is not None
                answer.append((q["id"], review.reply, review.model_step_limit, review.evidence))
            else:
                assert not review_steps(text) and is_choice_request(text)
                answer.append((q["id"], solve_choice(text)))
        signed[name] = dict(n=len(records),routes=digest(answer))
    return signed


if __name__ == "__main__":
    import mathtutor
    path = Path(mathtutor.__file__).resolve().parents[2]
    signed = verify()
    # Independently reconstruct the exact decisions at the earlier release.
    import subprocess
    import sys
    import tempfile
    import os
    base = "c4f2dade84440f7027df3d84c8ccd2aa14ece768"
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        archive = subprocess.check_output(["git","archive",base,"src"])
        subprocess.run(["tar","-xf","-","-C",tmp],input=archive,check=True)
        assert source_hash(Path(tmp)) == load("bank-solver.manifest")["product"]
        code = """import json, sys, types, mathtutor, pathlib
assert pathlib.Path(mathtutor.__file__).resolve().parents[2]==pathlib.Path(sys.argv[1]).resolve()
sys.modules['mathtutor.application.polygon_cuts']=types.SimpleNamespace(polygon_reply=lambda s: None)
from benchmarks.v3.consistency import verify
print(json.dumps(verify()))"""
        frozen = json.loads(subprocess.check_output([sys.executable,"-c",code,tmp],
                            env={**os.environ,"PYTHONPATH":str(Path(tmp).resolve()/"src")}))
    assert frozen==signed
    save("classification_routes.json",dict(before=base,after_sha256=source_hash(path),checks=signed))
    print("Matched",sum(v["n"] for v in signed.values()),"classification routes.")
