"""Supplement after the one-token position collapse. No answer keys during inference."""
import argparse
from collections import Counter
import copy
import json
from pathlib import Path
import re
import time

from benchmarks.highschool.compare import digest
from benchmarks.highschool.v2_external import MODEL, REVISION
from benchmarks.v3.freeze import ROOT
from benchmarks.v3.score import read, save, save_lines, summarize

BUDGET = 192
DIRECT = "只输出正确选项的一个大写字母。"
REQUEST = "请独立计算，用不超过 45 个汉字或一行算式说明关键步骤。最后单独一行写“答案：”和一个大写选项字母。不要复述题目。"


def payload():
    tasks = json.loads((ROOT/"paired.json").read_text(encoding="utf8"))
    assert len(tasks) == 96 and all(q["text"].endswith(DIRECT) for q in tasks)
    return tasks, [q["text"].removesuffix(DIRECT)+REQUEST for q in tasks]


def collect():
    from .deep_batch import collect as capture
    tasks, prompts = payload()
    deep = capture(prompts, BUDGET)
    assert len(deep) == len(tasks)
    ordinary = [[dict(role="user",content=p)] for p in prompts]
    path = ROOT/"reason-inputs.json"
    path.write_text(json.dumps(dict(qwen=ordinary,deep=deep),ensure_ascii=False),encoding="utf8")
    print(len(tasks),digest(prompts),digest(deep))


def prefix(ids):
    n = min(map(len,ids))-1
    for i in range(n):
        if any(seq[i]!=ids[0][i] for seq in ids[1:]):
            return i
    return n


def generate(path):
    import mlx.core as mx
    from mlx_lm import load
    from mlx_lm.models.cache import make_prompt_cache
    from mlx_lm.generate import batch_generate

    assert path.name == REVISION
    model,tok = load(str(path))
    model.set_dtype(mx.float16)
    mx.eval(model.parameters())
    mx.set_cache_limit(1024**3)
    inputs = json.loads((ROOT/"reason-inputs.json").read_text(encoding="utf8"))
    tasks,prompts = payload()
    metadata = dict(model=MODEL,revision=REVISION,thinking=False,max_tokens=BUDGET,sampling="greedy",
                    messages=digest(inputs),prompts=digest(prompts),data=digest(tasks),
                    code={p:digest(Path(p).read_bytes()) for p in ["benchmarks/v3/reason.py","benchmarks/v3/deep_batch.py"]})
    meta = ROOT/"reason.manifest"
    if meta.exists() and json.loads(meta.read_text())!=metadata:
        raise ValueError("Inputs have changed")
    meta.write_text(json.dumps(metadata,indent=2)+"\n")
    for arm,size in [("qwen",16),("deep",8)]:
        messages = inputs[arm]
        ids = [tok.encode(tok.apply_chat_template(m,tokenize=False,enable_thinking=False,
                          add_generation_prompt=True),add_special_tokens=False) for m in messages]
        assert len(ids)==96 and max(map(len,ids))<=8192
        # Cache identical preamble only. Greedy decoding sees all suffixes independently.
        common = prefix(ids)
        cache = None
        if common>256:
            cache = make_prompt_cache(model)
            mx.eval(model.model(mx.array([ids[0][:common]]),cache=cache))
            mx.eval([c.state for c in cache])
        else:
            common=0
        print(arm,"shared input tokens",common,flush=True)
        log = ROOT/f"reason-{arm}.jsonl"
        done = {json.loads(line)["id"] for line in log.read_text(encoding="utf8").splitlines()} if log.exists() else set()
        with log.open("a",encoding="utf8") as stream:
            for i in range(0,len(tasks),size):
                subset=[j for j in range(i,i+size) if tasks[j]["id"] not in done]
                if not subset:
                    continue
                start=time.monotonic()
                caches=[[copy.copy(c) for c in cache] for _ in subset] if cache else None
                batch=batch_generate(model,tok,[ids[j][common:] for j in subset],prompt_caches=caches,
                                     max_tokens=BUDGET,return_token_ids=True,prefill_batch_size=4,
                                     completion_batch_size=size,prefill_step_size=256)
                assert len(batch.texts)==len(subset)
                for j,answer,tokens in zip(subset,batch.texts,batch.token_ids):
                    row=dict(id=tasks[j]["id"],raw=answer,input_tokens=len(ids[j]),tokens=len(tokens),
                             message_sha=digest(messages[j]),capped=len(tokens)>=BUDGET)
                    print(json.dumps(row,ensure_ascii=False),file=stream,flush=True)
                print(arm,i+size,round(time.monotonic()-start,2),flush=True)
                del batch, caches
                mx.clear_cache()


def replay():
    from .deep_batch import replay as deliver
    tasks,prompts=payload()
    deep=json.loads((ROOT/"reason-inputs.json").read_text(encoding="utf8"))["deep"]
    ids=[q["id"] for q in tasks]
    trials=read("reason-deep",ids)
    assert all(trials[k]["message_sha"]==digest(m) for k,m in zip(ids,deep))
    delivered=deliver(prompts,deep,[trials[k]["raw"] for k in ids],BUDGET)
    assert len(delivered)==len(tasks)
    (ROOT/"reason-delivered.json").write_text(json.dumps(dict(zip(ids,delivered)),ensure_ascii=False),encoding="utf8")


def letter(value):
    line = value.strip().splitlines()[-1] if value.strip() else ""
    line = re.sub(r"\s+|\*|\$|\\[()]", "", line)
    line = re.sub(r"\\(?:boxed|text)\{([ABCD])\}",r"\1",line)
    m=re.fullmatch(r"(?:答案(?:是|为)?[:：]?)?([ABCD])[。.]?",line)
    return m[1] if m else ""


def score():
    tasks,prompts=payload()
    keys=json.loads((ROOT/"bank.keys").read_text())
    ids=[q["id"] for q in tasks]
    direct=read("bank-solver",keys)
    base=read("reason-qwen",ids)
    deep=read("reason-deep",ids)
    delivered=json.loads((ROOT/"reason-delivered.json").read_text(encoding="utf8"))
    assert all(base[k]["message_sha"]==digest([dict(role="user",content=p)]) for k,p in zip(ids,prompts))
    evidence=[]
    for q in tasks:
        k=q["id"]
        for arm in ["qwen","deep","v3"]:
            local=arm=="v3" and bool(direct[k]["response"])
            source=deep[k] if arm=="deep" else base[k]
            output=direct[k]["response"] if local else (delivered[k] if arm=="deep" else source["raw"])
            capped=not local and source["capped"]
            pred="" if capped else letter(output)
            evidence.append(dict(id=k,system=arm,group=q["group"],task=q["task"],prediction=pred,
                                 valid=bool(pred),ok=pred==keys[k],calls=int(not local),capped=capped,
                                 output_sha=digest(output),tokens=0 if local else source["tokens"]))
    result=summarize(evidence,["qwen","deep","v3"],"qwen")
    for arm,values in result["arms"].items():
        values["capped"]=sum(r["capped"] for r in evidence if r["system"]==arm)
        values["distribution"]=dict(Counter(r["prediction"] or "invalid" for r in evidence if r["system"]==arm))
    result["manifest"]=json.loads((ROOT/"reason.manifest").read_text())
    save("reason_scores.json",result)
    save_lines("reason_predictions.jsonl",evidence)
    print(result["arms"])


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("stage",choices=["collect","generate","replay","score"])
    parser.add_argument("directory",nargs="?",type=Path)
    args=parser.parse_args()
    if args.stage=="generate":
        generate(args.directory)
    else:
        {"collect":collect,"replay":replay,"score":score}[args.stage]()
