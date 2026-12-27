"""Post-hoc sensitivity to putting an explicit final choice on the preceding line."""
import json
import re

from benchmarks.v3.reason import letter, payload
from benchmarks.v3.score import ROOT, read, save, save_lines, summarize


def final_choice(text):
    strict = letter(text)
    if strict:
        return strict
    # A letter inside an equation, options list or explanation is insufficient.
    hits = list(re.finditer(r"答案\s*(?:是|为)?\s*[：:]", text))
    if len(hits) != 1:
        return ""
    tail = text[hits[0].end():].strip()
    return letter(tail) if "\n" not in tail else ""


def run():
    tasks,_ = payload()
    ids = [q["id"] for q in tasks]
    base = read("reason-qwen",ids)
    deep = read("reason-deep",ids)
    official = json.loads((ROOT/"reason-delivered.json").read_text(encoding="utf8"))
    solver = {r["id"]:r["response"] for r in map(json.loads,(ROOT/"bank-solver.jsonl").read_text().splitlines())}
    rows = []
    for q in tasks:
        k=q["id"]
        for arm in ["qwen","deep","v3"]:
            local = arm=="v3" and bool(solver[k])
            capped = not local and (deep if arm=="deep" else base)[k]["capped"]
            answer = solver[k] if local else (official[k] if arm=="deep" else base[k]["raw"])
            choice = "" if capped else final_choice(answer)
            rows.append(dict(id=k,system=arm,group=q["group"],task=q["task"],prediction=choice,
                             valid=bool(choice),calls=int(not local),capped=capped))
    gold=json.loads((ROOT/"bank.keys").read_text())
    for r in rows:
        r["ok"]=r["prediction"]==gold[r["id"]]
    result=summarize(rows,["qwen","deep","v3"],"qwen")
    result["v3_minus_deep"]=summarize(rows,["qwen","deep","v3"],"deep")["v3_minus_reference"]
    save_lines("format_predictions.jsonl",rows)
    save("format_scores.json",result)
    print(result["arms"])


if __name__=="__main__":
    run()
