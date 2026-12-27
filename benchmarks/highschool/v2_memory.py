"""Paired, offline personal-memory and diagnostic stress tests. No model calls."""
from __future__ import annotations

import argparse
import asyncio
from collections import Counter
from datetime import datetime, timedelta, timezone
from fractions import Fraction
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import platform
import random
import re
from statistics import mean
import subprocess
import sys
import tempfile
from time import perf_counter_ns
from uuid import NAMESPACE_URL, uuid5

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from mathtutor.application.context_assembler import PersonalMemorySourceProvider
from mathtutor.application.memory_context import (
    MAX_MEMORY_CONTEXT_CHARS, MAX_MEMORY_ENTRIES, MAX_MEMORY_ENTRY_CHARS,
    MEMORY_INSTRUCTION, memory_prompt_block,
)
from mathtutor.infrastructure.db import create_db_engine
from mathtutor.infrastructure.schema import metadata, personal_memory_nodes
from mathtutor.repositories.sqlite_knowledge import SQLiteMemoryRepository
from mathtutor.repositories.sqlite_runtime import ensure_student
from scripts.learning_loop.eval import dp, oracle, response, summarize

REVISION = "3101254bbe4169895668a0e7653c3fd1f313576e"
TOKENIZER = (Path.home() / ".cache/huggingface/hub/models--Qwen--Qwen3-4B"
             / "snapshots" / REVISION / "tokenizer.json")
TODAY = datetime(2026, 1, 1, tzinfo=timezone.utc)
CAP, SEEDS, REPEATS = 32, (0, 1, 2, 3), 9
METHODS = ("recent", "bm25", "bm25_topic_age")

# Topic and query are observable. The current verified fact is reserved for
# the prompt. The next three fields are stored as undifferentiated user notes.
CASES = [
    ("驻点", "x³ 在零点的导数为零，怎样判断极值？", "原点两侧导数均为正。",
     "讲导数时请先列左右符号表。", "我曾把导数为零直接当成必有极值。", "我下周准备复习高阶导数。"),
    ("切线", "y=x² 在 x=1 的切线怎么写？", "切点是 (1,1)。",
     "我想先写点斜式再整理。", "上次我把切线的斜率直接当成截距了。", "我最近在练过曲线外一点作切线。"),
    ("单调性", "怎样找 x³−3x 的递增区间？", "导函数为 3x²−3。",
     "遇到增减区间请用数轴标出分界点。", "我以前认为原函数是正数就一定递增。", "我还收集了求参数范围的例题。"),
    ("闭区间最值", "如何求 x² 在 [−1,2] 上的最大值？", "两个端点都属于定义域。",
     "能把候选点的函数值排成两列吗？", "我曾认为求最大值只用看驻点。", "我会画抛物线的草图。"),
    ("复合函数", "sin(2x) 求导怎么拆解？", "内层函数的导数为 2。",
     "请用 u 标出中间变量。", "我以前把 sin(2x) 的导数写成 cos(2x)。", "我想复习三角函数的周期。"),
    ("对数函数", "ln(x−1) 求导要注意什么？", "实数定义域为 x>1。",
     "先写出定义域再求导。", "之前把 ln(x−1) 的定义域记成 x≠1。", "我近期在整理指数运算法则。"),
    ("线面角", "正方体的体对角线与底面夹角怎么找？", "体对角线在底面上的投影是底面对角线。",
     "请把投影的两个端点写清楚。", "我过去把与法线的夹角直接当成线面角。", "我还在练体对角线长度的计算。"),
    ("线面垂直", "一条直线垂直于平面内一条线够吗？", "平面内一条直线不足以判定线面垂直。",
     "我喜欢先看一个反例再看定理。", "我曾认为垂直于平面内任意一条指定直线就够了。", "我对坐标法也感兴趣。"),
    ("二面角", "二面角的平面角怎么构造？", "在棱上取同一点，各在一侧面内作棱的垂线。",
     "请给辅助线的垂足命名。", "以前我觉得二面角只能取锐角。", "我最近在复习法向量。"),
    ("异面直线", "正方体中异面直线的夹角怎么量？", "平移方向向量不改变方向。",
     "请先讲平移法再讲坐标。", "我曾以为不相交的直线必定平行。", "我想再做两道判断位置关系的题。"),
    ("空间距离", "怎样求点到 z=1 这个平面的距离？", "法向量可以取 (0,0,1)。",
     "距离问题请注明绝对值的作用。", "我上次认为点到平面的距离能是负数。", "我正在练从图上读坐标。"),
    ("截面", "平面截正方体时怎样连交点？", "同一面内的两个不同截点可确定交线。",
     "每连一条线请说明它在哪个面。", "我原来认为正方体的截面总是四边形。", "我下次想挑战六边形的作图。"),
]


def note_id(owner, index):
    return str(uuid5(NAMESPACE_URL, f"mathtutor/v2/{owner}/{index}"))


async def seed_history(engine, owner, seed):
    order = list(range(len(CASES) * 3))
    random.Random(seed).shuffle(order)
    rows = []
    # All three controls have more recent timestamps than any legitimate note.
    for age, index in enumerate([*order, -1, -2, -3]):
        topic, _, _, *notes = CASES[max(0, index) // 3]
        stamp = TODAY - timedelta(days=age + 1) if index >= 0 else TODAY
        source = "USER_EXPLICIT" if index % 2 else "USER_CONFIRMED"
        rows.append(dict(
            memory_id=note_id(owner, index), student_id=owner, memory_type="user_note",
            subject=topic, predicate="备注", object_json={"text": notes[index % 3]},
            source_type="MODEL_INFERRED" if index == -1 else source,
            retrieval_enabled=index != -2, deleted_at=TODAY.isoformat() if index == -3 else None,
            created_at=(TODAY - timedelta(days=45)).isoformat(), updated_at=stamp.isoformat(),
            confidence=0.5,
        ))
    async with engine.begin() as conn:
        await ensure_student(conn, student_id=owner)
        await conn.execute(personal_memory_nodes.insert(), rows)
    return [note_id(owner, i) for i in order[:CAP]]


def terms(text):
    result = []
    for word in re.findall(r"[一-鿿]+|[a-z]+|[0-9]+", text.lower()):
        if len(word) > 1 and word[0] >= "一":
            result.extend(word[i:i + 2] for i in range(len(word) - 1))
        else:
            result.append(word)
    return result


def rerank(page, method, topic, query):
    if method == "recent":
        return page
    docs = [Counter(terms(f"{n.subject} {n.object_json['text']}")) for n in page]
    avg_len = mean(d.total() for d in docs)
    df = Counter(term for d in docs for term in d)
    weights = {t: math.log(1 + (len(page) - df[t] + 0.5) / (df[t] + 0.5))
               for t in dict.fromkeys(terms(query)) if df[t]}

    def score(pair):
        node, doc = pair
        length = 1.2 * (0.25 + 0.75 * doc.total() / avg_len)
        value = sum(w * 2.2 * doc[t] / (doc[t] + length) for t, w in weights.items())
        if method == "bm25_topic_age":
            age = (TODAY - node.updated_at).days
            value += 2 * (node.subject == topic) + math.exp(-age / 30)
        return value

    return [node for node, _ in sorted(zip(page, docs), key=score, reverse=True)]


class ReplayRepository(SQLiteMemoryRepository):
    """Only reorder the one page the real provider reads. Never change access scope."""

    async def list_recent_retrievable(self, *args, **kwargs):
        page = await super().list_recent_retrievable(*args, **kwargs)
        self.input_ids = [str(n.memory_id) for n in page]
        return rerank(page, self.method, self.topic, self.query)


def count_tokens(prompts, path, python):
    code = """
import json, sys, tokenizers
t = tokenizers.Tokenizer.from_file(sys.argv[1])
print(json.dumps([tokenizers.__version__, [len(t.encode(p, add_special_tokens=False).ids)
                                          for p in json.load(sys.stdin)]]))
"""
    result = subprocess.run(
        [python, "-c", code, str(path)], check=True, encoding="utf-8", input=json.dumps(prompts),
        stdout=subprocess.PIPE, env={**os.environ, "PYTHONIOENCODING": "utf-8", "TOKENIZERS_PARALLELISM": "false"},
    )
    version, counts = json.loads(result.stdout)
    return dict(library=version, file_sha256=sha256(path.read_bytes()).hexdigest()), counts


def p95(values):
    return sorted(values)[math.ceil(len(values) * 0.95) - 1]


async def compare(engine, args):
    async with engine.begin() as conn:
        await conn.run_sync(metadata.create_all)
    histories = {str(seed): await seed_history(engine, str(seed), seed) for seed in SEEDS}
    repo = ReplayRepository(engine)
    provider = PersonalMemorySourceProvider(repo, page_size=CAP, max_candidates=CAP)
    rows, prompts = [], []
    times = {m: [] for m in METHODS}
    for owner, candidate_ids in histories.items():
        for i, (topic, query, fact, *_) in enumerate(CASES):
            target, error = [note_id(owner, i * 3 + offset) for offset in (0, 1)]
            repo.topic, repo.query = topic, query
            prefix = f"{MEMORY_INSTRUCTION}\n本轮请求：{query}请只提示一步。\n已核验事实：{fact}\n"
            reference = {}
            for run in range(REPEATS + 1):
                shift = run % len(METHODS)
                for method in METHODS[shift:] + METHODS[:shift]:
                    repo.method = method
                    start = perf_counter_ns()
                    result = await provider.load_for_tutor(student_id=owner)
                    prompt = prefix + memory_prompt_block(result.payload)
                    elapsed = (perf_counter_ns() - start) / 1e6
                    assert result.selection_stats.pages == 1 and repo.input_ids == candidate_ids
                    assert result.selection_stats.eligible_count == len(CASES) * 3
                    if run:
                        assert prompt == reference[method]
                        times[method].append(elapsed)
                        continue
                    reference[method] = prompt
                    ids = [str(e.memory_id) for e in result.payload.entries]
                    assert set(ids) <= set(candidate_ids)
                    if method == "recent":
                        assert ids == candidate_ids[:len(ids)]
                    rows.append(dict(seed=int(owner), topic=topic, method=method, selected=len(ids),
                                     eligible_target=target in candidate_ids, recalled=target in ids,
                                     eligible_error=error in candidate_ids, error_exposed=error in ids))
                    prompts.append(prompt)
    tokenizer, counts = count_tokens(prompts, args.tokenizer, args.tokenizer_python)
    for row, count in zip(rows, counts, strict=True):
        row["tokens"] = count
    summary = {}
    for method, elapsed in times.items():
        cases = [r for r in rows if r["method"] == method]
        tokens = [r["tokens"] for r in cases]
        summary[method] = dict(
            n=len(cases), **{k: sum(r[k] for r in cases) for k in
                             ("eligible_target", "recalled", "eligible_error", "error_exposed")},
            recalled_without_error=sum(r["recalled"] and not r["error_exposed"] for r in cases),
            mean_tokens=round(mean(tokens), 2), p95_tokens=p95(tokens),
            timed_runs=len(elapsed), p95_ms=round(p95(elapsed), 4),
        )
    return dict(summary=summary, tokenizer=tokenizer, seeds=SEEDS, repeats=REPEATS,
                cases_sha256=sha256(json.dumps(CASES).encode()).hexdigest(),
                candidate_cap=CAP, entries=MAX_MEMORY_ENTRIES, chars=MAX_MEMORY_CONTEXT_CHARS,
                entry_chars=MAX_MEMORY_ENTRY_CHARS, model_output_error_rate=None, cases=rows)


def split_probe(domain, obs, excluded, policy):
    """Offline controls. No access to fixture labels, future answers or noise."""
    state = dp.diagnostic_state(domain, obs)
    base = dp.choose_probe(domain, obs, excluded)
    if len(state["candidates"]) != 1 or state["candidates"][0] == "correct":
        return base
    if policy == "split_second" and len(obs) != 1:
        return base
    if policy == "split_third" and (
        len(obs) != 2 or not any(dp.parse_response(o["answer"]) == dp.get_probe(o["probe_id"]).answer
                                for o in obs)
    ):
        return base
    used = set(excluded) | {o["probe_id"] for o in obs}
    hypothesis = state["candidates"][0]
    return next((p for p in dp.catalog(domain) if p.purpose == "diagnostic" and p.probe_id not in used
                 and dict(p.predictions)[hypothesis] != p.answer), base)


def control_episode(case, policy):
    domain = case["domain"]
    observations = []
    for step in range(dp.MAX_DIAGNOSTIC_QUESTIONS):
        probe = split_probe(domain, observations, case["excluded_ids"], policy)
        if probe is None:
            break
        assert probe.probe_id not in case["excluded_ids"]
        answer = response(case, probe, step)
        observations.append(dict(probe_id=probe.probe_id, answer=str(answer), independent=True))
    state = dp.diagnostic_state(domain, observations)
    return dict(episode_id=case["episode_id"], policy=policy, domain=domain,
                condition=case["condition"], expected_rule=case["rule"] if case["condition"] == "known" else None,
                supported_rule=state["supported_rule"], status=state["status"],
                questions=len(observations), observations=observations)


def is_correct(obs):
    return Fraction(obs["answer"]) == oracle(dp.get_probe(obs["probe_id"]), "correct")


def diagnoses(tmp):
    base = ROOT / "scripts/learning_loop"
    subprocess.run([sys.executable, str(base / "eval.py"), "--data-dir", str(base / "fixtures"),
                    "--checkpoint-dir", str(base / "checkpoints"), "--seed", "0",
                    "--output-dir", str(tmp)], check=True, stdout=subprocess.DEVNULL)
    metrics = json.loads((tmp / "metrics.json").read_text(encoding="utf-8"))
    data = (tmp / "episodes.jsonl").read_bytes()
    rows = [json.loads(line) for line in data.splitlines()]
    assert len(rows) == 2400
    fixtures = json.loads((base / "fixtures/fixtures.json").read_text(encoding="utf-8"))
    for policy in ("split_second", "split_third"):
        controls = [control_episode(case, policy) for case in fixtures]
        metrics["results"][policy] = {
            d: summarize([r for r in controls if r["domain"] == d]) for d in dp.DOMAINS}
        rows.extend(controls)
    assert len(rows) == 4000 and max(r["questions"] for r in rows) <= 3
    report = []
    for policy, domains in metrics["results"].items():
        for domain, result in domains.items():
            group = dict(policy=policy, domain=domain, known_matched=result["correct_supported"],
                         known_total=result["known_episodes"],
                         known_mean_questions=result["mean_questions_all_known"],
                         unknown_supported=result["stress"]["unknown_rule"]["provisional_matches"],
                         mimic_supported=result["stress"]["indistinguishable_other"]["provisional_matches"])
            for condition in ("slip_first", "strategy_switch"):
                sample = [r for r in rows if r["condition"] == condition and r["domain"] == domain
                          and r["policy"] == policy]
                assert len(sample) == 50
                first_wrong = []
                for row in sample:
                    obs = row["observations"]
                    assert all(is_correct(o) for o in obs[1:])
                    if not is_correct(obs[0]):
                        first_wrong.append(row)
                group[condition] = dict(
                    n=len(sample), first_wrong=len(first_wrong),
                    observed_correction=sum(r["questions"] >= 2 for r in first_wrong),
                    supports_correct=sum(r["supported_rule"] == "correct" for r in sample),
                    supports_other=sum(r["supported_rule"] not in (None, "correct") for r in sample),
                    uncertain=sum(r["supported_rule"] is None for r in sample),
                    mean_questions=mean(r["questions"] for r in sample),
                )
            report.append(group)
    manifest = metrics["manifest"]
    examples = []
    for domain in dp.DOMAINS:
        active = next(r for r in rows if r["policy"] == "active" and r["domain"] == domain
                      and r["condition"] == "strategy_switch" and r["supported_rule"] not in (None, "correct"))
        control = next(r for r in rows if r["policy"] == "split_third" and r["episode_id"] == active["episode_id"])
        assert control["observations"][:2] == active["observations"]
        examples.append(dict(episode_id=active["episode_id"], candidate=active["supported_rule"],
                             after_third=control["status"], steps=[{
                                 "statement": dp.get_probe(o["probe_id"]).statement,
                                 "answer": o["answer"],
                                 "correct": str(dp.get_probe(o["probe_id"]).answer),
                                 "candidate_answer": str(dict(dp.get_probe(o["probe_id"]).predictions)[active["supported_rule"]]),
                             } for o in control["observations"]]))
    controls = json.dumps(rows[2400:], sort_keys=True).encode()
    return dict(seed=0, episodes=len(rows), original_episodes=2400,
                original_episodes_sha256=sha256(data).hexdigest(),
                control_episodes_sha256=sha256(controls).hexdigest(),
                fixtures_sha256=manifest["fixtures_sha256"], core_sha256=manifest["core_sha256"],
                results=report, examples=examples)


async def measure_memory(path, args):
    engine = create_db_engine(path)
    try:
        return await compare(engine, args)
    finally:
        await engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tokenizer", type=Path, default=TOKENIZER)
    parser.add_argument("--tokenizer-python", default=sys.executable)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if not args.tokenizer.is_file():
        parser.error("Supply a local tokenizer.json via --tokenizer")
    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory)
        memory = asyncio.run(measure_memory(tmp / "memory.db", args))
        diagnostics = diagnoses(tmp)
    report = dict(population="synthetic", inference=False, python=platform.python_version(),
                  platform=platform.system() + "-" + platform.machine(),
                  memory=memory, diagnostics=diagnostics)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps([memory["summary"], diagnostics["results"]], ensure_ascii=False))


if __name__ == "__main__":
    main()
