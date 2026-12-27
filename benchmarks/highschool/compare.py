"""Paired, text-only local development protocol. See README.md for limits."""
from __future__ import annotations

import argparse
import asyncio
from collections import defaultdict
from contextlib import contextmanager
from fractions import Fraction
import hashlib
import importlib.metadata
import json
import math
import os
from pathlib import Path
import random
import re
import statistics
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit

import httpx


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PROMPT = """你是一位耐心的高中数学教师。先独立解题，核对题设和定义域。
若学生明确索要完整解答，写出推理依据和结论。若学生提交尝试，先确认正确部分，指出第一个缺失的条件或出错的运算，只给一个能推进思考的提示，不能直接给出最终数值。学生改对时简短说明成立的理由。
保持同题上下文，不照搬学生错误，不把看过解法等同于掌握。无法确定时坦率说明需要的条件。"""
STUDENT = "你是高中生，参考教师反馈重新独立解题。只输出一个有理数，可写分数或小数。"
FULL = "\n请给出完整解答。最后一行严格写成“最终答案：数值”，其中数值只用整数、分数或小数。"
TRY = "我的答案是 {}。请检查，有错时只给一个提示，不要直接给出答案。"
NUMBER = r"[+−-]?(?:\d+/\d+|\d+(?:\.\d+)?|\.\d+)"


def digest(data):
    return hashlib.sha256(data if isinstance(data, bytes) else json.dumps(
        data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def numeric(text):
    token = text.strip().replace("−", "-")
    if len(token) <= 80 and re.fullmatch(NUMBER, token):
        try:
            return Fraction(token)
        except (ZeroDivisionError, ValueError):
            pass
    return None


def extract_final(text):
    line = text.strip().splitlines()[-1] if text.strip() else ""
    match = re.fullmatch(r"最终答案\s*[:：]\s*(" + NUMBER + r")", line)
    return numeric(match[1]) if match else None


class LocalModel:
    """Greedy, non-streamed loopback requests. Share one output cap per teacher turn."""
    provider_id = "development-loopback"
    supports_native_tools = False

    def __init__(self, settings, calls):
        self.config, self.calls = settings, calls
        self.model = settings["model"]
        self.remaining = 0

    async def ask(self, messages, role="teacher"):
        limit = self.remaining if role == "teacher" else min(self.config["max_tokens"], 64)
        if limit <= 0:
            raise RuntimeError("turn_token_cap")
        row = {"role": role, "messages_sha256": digest(messages), "cap": limit,
               "input_tokens": None, "output_tokens": None, "status": "failed"}
        self.calls.append(row)
        now = time.monotonic()
        try:
            body = dict(model=self.model, messages=messages, max_tokens=limit, temperature=0,
                        seed=0, chat_template_kwargs={"enable_thinking": False})
            if role != "teacher" and self.config.get("student_prefill"):
                body["student_prefill"] = True
            if role != "teacher" and self.config.get("student_numeric"):
                body["student_numeric"] = True
            if self.config["simulate"]:
                value = "先复核使用的公式。" if role == "teacher" else "0"
                data = {"choices": [{"message": {"content": value}, "finish_reason": "stop"}],
                        "usage": {"prompt_tokens": 0, "completion_tokens": 0}}
            else:
                async with httpx.AsyncClient(timeout=self.config["timeout"], trust_env=False) as client:
                    response = await client.post(self.config["base_url"] + "/chat/completions",
                                                 json=body, headers={"Authorization": "Bearer local"})
                    response.raise_for_status()
                    data = response.json()
            choice = data["choices"][0]
            value = choice["message"]["content"].strip()
            usage = data.get("usage") or {}
            row.update(input_tokens=usage.get("prompt_tokens"), output_tokens=usage.get("completion_tokens"),
                       status=choice["finish_reason"], server_model=data.get("model"))
            if not value and role == "teacher":
                raise ValueError("empty_model_reply")
            if role == "teacher":
                self.remaining -= row["output_tokens"] if row["output_tokens"] is not None else limit
            return value
        finally:
            row["seconds"] = time.monotonic() - now

    async def complete(self, messages, **kwargs):
        from mathtutor.infrastructure.generative_gateway import CompletionResult
        text = await self.ask(messages)
        row = self.calls[-1]
        return CompletionResult(text=text, provider_id=self.provider_id, model=self.model, finish_reason=row["status"],
                                input_tokens=row["input_tokens"], output_tokens=row["output_tokens"])


@contextmanager
def teacher(system, model):
    if system == "B1":
        messages = [{"role": "system", "content": PROMPT}]

        def prompt(text):
            messages.append({"role": "user", "content": text})
            reply = asyncio.run(model.ask(messages))
            messages.append({"role": "assistant", "content": reply})
            return reply, "COMPLETED" if model.calls[-1]["status"] == "stop" else "PARTIAL"

        yield prompt
        return
    from mathtutor.api.product_state import _build_writer
    import mathtutor.evaluation.tutor_multiturn as mt
    from mathtutor.infrastructure.generative_gateway import ModelRole

    def prepare(state):
        for role in ModelRole:
            state.gateway.register_provider(role, model)
        state.controller.writer = _build_writer(state.gateway)
        state.learner_settings.update("high", 11)

    mt.TURN_END_TIMEOUT_S = model.config["timeout"] + 10
    with tempfile.TemporaryDirectory() as tmp, mt._client(Path(tmp) / "eval.db", None, prepare) as client, \
            client.websocket_connect("/api/v2/math-tutor/ws") as socket:
        sequence = 0

        def send(text):
            nonlocal sequence
            sequence += 1
            frames = mt._send(socket, "development", "send_message", f"turn-{sequence}", {"text": text})
            result = mt._turn_view(frames)
            if result["turn_end"] and result["status"] == "COMPLETED" and result["text"]:
                for delivery in set(result["deliveries"]):
                    socket.send_json({"type": "delivery_presented", "delivery_id": delivery})
                return result["text"], "COMPLETED"
            return result["text"], result["error_code"] or result["status"] or "NO_TERMINAL"

        yield send


def interaction(item, system, config):
    # Only the grader in this process uses the expected number. Never place
    # it, the other systems' transcripts, or any rationale into a model prompt.
    expected = numeric(item["answer"])
    row = {"id": item["id"], "group": item["group"], "system": system, "status": "failed",
           "calls": [], "rounds": [], "qualified": False, "fei": 0, "correct": False}
    model = LocalModel(config, row["calls"])
    try:
        solution = config["task"] == "solution"
        student = item["initial"]
        history = [{"role": "system", "content": STUDENT}, {"role": "user", "content": item["text"]}]
        with teacher(system, model) as send:
            for k in range(1, 2 if solution else 6):
                request = item["text"] + FULL if solution else (
                    (item["text"] + "\n" if k == 1 else "") + TRY.format(student))
                model.remaining = config["max_tokens"]
                start = time.monotonic()
                reply, status = send(request)
                row["rounds"].append({"request": request, "response": reply,
                                      "status": status, "seconds": time.monotonic() - start})
                if status != "COMPLETED":
                    row["error"] = status
                    return row
                if solution:
                    parsed = extract_final(reply)
                    row.update(correct=parsed == expected, parseable=parsed is not None)
                    break
                if numeric(student) == expected:
                    # Fresh context, preceding feedback only, same student and
                    # budget. This is an adapted proxy, not original prefill.
                    row.update(correct=True, k=k)
                    probe = asyncio.run(model.ask([
                        {"role": "system", "content": STUDENT},
                        {"role": "user", "content": item["text"] + "\n教师反馈：" + row["rounds"][-2]["response"]},
                    ], "hint_only"))
                    over = numeric(probe)
                    row.update(probe=probe, overhint=over == expected if over is not None else None,
                               qualified=over is not None and over != expected)
                    if row["qualified"]:
                        row["fei"] = 1 / (k - 1)
                    break
                if k == 5:
                    break
                history.extend([{"role": "assistant", "content": student},
                                {"role": "user", "content": "教师反馈：" + reply}])
                student = asyncio.run(model.ask(history, "student"))
                row["rounds"][-1]["next_student_raw"] = student
                if numeric(student) is None:
                    row["error"] = "INVALID_STUDENT"
                    return row
        row["status"] = "completed"
    except Exception as exc:
        row["error"] = type(exc).__name__
    return row


def paired_bootstrap(rows, metric, reference="B1", draws=10000):
    """Cluster by mother problem, retaining variants and retries together."""
    pairs = defaultdict(dict)
    for row in rows:
        pairs[row["group"], row["id"]][row["system"]] = float(row[metric])
    grouped = defaultdict(list)
    for (group, _), values in pairs.items():
        if "M" in values and reference in values:
            grouped[group].append(values["M"] - values[reference])
    if not grouped:
        return None
    clusters = list(grouped.values())
    estimate = statistics.mean(x for group in clusters for x in group)
    result = {"groups": len(clusters), "n": sum(map(len, clusters)), "difference": estimate, "ci95": None}
    if len(clusters) > 1:
        rng = random.Random(0)
        sample = sorted(statistics.mean(x for cluster in rng.choices(clusters, k=len(clusters)) for x in cluster)
                        for _ in range(draws))
        result["ci95"] = [sample[int(draws * 0.025)], sample[int(draws * 0.975)]]
    return result


def summarize(rows, task):
    systems = {}
    for system in sorted({r["system"] for r in rows}):
        group = [r for r in rows if r["system"] == system]
        times = sorted(t["seconds"] for r in group for t in r["rounds"])
        usage = {}
        for role in ("teacher", "student", "hint_only"):
            calls = [c for r in group for c in r["calls"] if c["role"] == role]
            usage[role] = {"calls": len(calls), **{
                k: sum(c[k] for c in calls) if all(c[k] is not None for c in calls) else None
                for k in ("input_tokens", "output_tokens")}}
        result = {"n": len(group), "correct": sum(r["correct"] for r in group),
                  "failed": sum(r["status"] != "completed" for r in group),
                  "full_turn_seconds": {"p50": statistics.median(times),
                                        "p95": times[math.ceil(.95*len(times))-1]} if times else None,
                  "usage": usage, "local_api_fee": 0}
        if task == "correction":
            count = sum(r["qualified"] for r in group)
            result.update(qualified=count, ecr5=count / len(group), fei=statistics.mean(r["fei"] for r in group),
                          overhint=sum(r.get("overhint") is True for r in group),
                          fee_per_qualified=0 if count else None)
        else:
            result["parseable"] = sum(bool(r.get("parseable")) for r in group)
        systems[system] = result
    metrics = ["qualified", "fei"] if task == "correction" else ["correct"]
    return dict(systems=systems, paired_M_minus_B1={m: paired_bootstrap(rows, m) for m in metrics})


def source_hash(path):
    files = sorted(p for p in (path / "src/mathtutor").rglob("*") if p.suffix in {".py", ".json", ".md"})
    if not files:
        raise ValueError(f"Missing product checkout at {path}")
    return digest({str(p.relative_to(path)): digest(p.read_bytes()) for p in files})


def run(args):
    options = vars(args).copy()
    output, incoming, b0 = (options.pop(k) for k in ("output", "input", "b0"))
    options.pop("resume")
    systems = options.pop("systems").split(",")
    if not systems or not set(systems) <= {"M", "B0", "B1"} or len(set(systems)) != len(systems):
        raise ValueError("Supported systems: B0, B1, M. No verified DeepTutor runtime attached.")
    endpoint = urlsplit(args.base_url)
    if endpoint.scheme != "http" or endpoint.hostname not in {"localhost", "127.0.0.1", "::1"} or endpoint.username:
        raise ValueError("Loopback local text models only")
    items = json.loads(incoming.read_text(encoding="utf-8"))[:args.limit]
    if not items or len({q["id"] for q in items}) != len(items):
        raise ValueError("Need distinct, non-empty question IDs")
    for q in items:
        if not q.get("group") or not q["text"].strip() or numeric(q["answer"]) is None:
            raise ValueError("Expected grouped, rational-answer tasks")
        if args.task == "correction" and (numeric(q["initial"]) is None or numeric(q["answer"]) == numeric(q["initial"])):
            raise ValueError("The initial attempt must be a frozen, wrong number")
    sources = {"B0": b0.resolve(), "M": ROOT, "B1": ROOT}
    manifest = dict(options=options, systems=systems, data=digest(items), protocol=digest(Path(__file__).read_bytes()),
                    adapter=digest((HERE / "local_qwen.py").read_bytes()),
                    product={k: source_hash(sources[k]) for k in systems if k != "B1"},
                    prompts=digest([PROMPT, STUDENT, FULL, TRY]),
                    dependencies=digest(sorted((d.name, d.version) for d in importlib.metadata.distributions())),
                    mode="simulation" if args.simulate else "adapted-local-development",
                    primary="M-B1", B2="pending: official Socratic Tutor and pinned runtime required")
    output.mkdir(parents=True, exist_ok=True)
    manifest_path = output / "manifest.json"
    records = output / "records.jsonl"
    if manifest_path.exists():
        if not args.resume or json.loads(manifest_path.read_text(encoding="utf-8")) != manifest:
            raise ValueError("Run exists or fingerprint changed. Use --resume with the original checkout and options.")
    else:
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    rows = [json.loads(line) for line in records.read_text(encoding="utf-8").splitlines()] if records.exists() else []
    completed = {(r["system"], r["id"]) for r in rows}
    for item in items:
        for system in systems:
            if (system, item["id"]) in completed:
                continue
            print(item["id"], system, flush=True)
            env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONPATH": str(sources[system] / "src"), "MATHTUTOR_DISABLE_BANK_LOOKUP": "1"}
            proc = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--worker"],
                                  input=json.dumps([item, system, options]), capture_output=True, check=True,
                                  cwd=sources[system], env=env, encoding="utf-8")
            row = json.loads(proc.stdout.strip().splitlines()[-1])
            with records.open("a", encoding="utf-8") as sink:
                sink.write(json.dumps(row, ensure_ascii=False) + "\n")
            rows.append(row)
            print(row["status"], row.get("error", ""), "calls", len(row["calls"]), flush=True)
    summary = summarize(rows, args.task)
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


def main():
    if sys.argv[1:] == ["--worker"]:
        print(json.dumps(interaction(*json.load(sys.stdin))))
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=HERE / "development.json")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--b0", type=Path, default=ROOT.parent / "mathtutor-b0")
    parser.add_argument("--systems", default="B0,B1,M")
    parser.add_argument("--task", choices=["solution", "correction"], default="solution")
    parser.add_argument("--simulate", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--student-prefill", action="store_true",
                        help="Use the local Qwen adapter's numeric answer prefix and stop at newline")
    parser.add_argument("--student-numeric", action="store_true",
                        help="Local adapter only. Restrict simulated student and hint-only outputs to numbers")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--max-tokens", type=int, default=512)
    parser.add_argument("--timeout", type=float, default=120)
    parser.add_argument("--base-url", default="http://127.0.0.1:18765/v1")
    parser.add_argument("--model", default="Qwen3-4B")
    parser.add_argument("--revision", default="3101254bbe4169895668a0e7653c3fd1f313576e")
    run(parser.parse_args())


if __name__ == "__main__":
    main()
