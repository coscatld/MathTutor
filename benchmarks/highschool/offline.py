"""Offline regression on *seen* high school items. Invoke with PYTHONPATH=<checkout>/src."""
import argparse
import asyncio
import json
import math
import re
import statistics
import tempfile
import time
from pathlib import Path

from mathtutor.application.bounded_calculus import derivative_question_receipt
from mathtutor.application.bounded_rational_equation import rational_equation_receipt
from mathtutor.application.constraint_layer import boundary_response, evaluate_constraints
from mathtutor.application.math_claims import certify
from mathtutor.application.message_intent import classify_user_message, ConversationIntent
from mathtutor.application.verification_backend import InProcessVerificationBackend
from mathtutor.evaluation.tutor_multiturn import _client, _send, _turn_view

ROOT = Path(__file__).resolve().parent
BLOCK = re.compile("超出当前可逐步核验|还不能可靠地解析|原题尚无可核验|当前没有可用的模型讲解")
MODES = {"direct": None, "hint": "request_hint", "solution": "request_solution", "check": "send_message"}
NEGATIVE = ["如图，求图中标记的角。", "已知长方体的底面长宽分别为3和4，求体积。", "已知正方体棱长为0，求直线 AC₁ 与平面 ABCD 所成角。",
            "求 f(x)=ln(x)/x 在 [-5,-1] 上的最大值。", "因为直线垂直于平面内一条直线，所以它垂直于平面，对吗？"]


async def notation(backend):
    rows = []
    for pair in [("<=", ">="), ("≤", "≥"), (r"\le", r"\ge"), (r"\leq", r"\geq"), (r"\leqslant", r"\geqslant")]:
        for b in (-5, -2, 0, 1, 2, 7):
            for i, op in enumerate(("<=", ">=")):
                for j, symbol in enumerate(pair):
                    anchor = ("linear_inequality", f"2x {op} {2*b}")
                    text = f"所以 $x {symbol} {b}$。"
                    counts = (await certify(text, backend, anchor=anchor)).counts()
                    match = counts == dict(verified=int(i == j), refuted=int(i != j), unchecked=0)
                    rows.append(dict(anchor=anchor[1], claim=text, counts=counts, match=match))
    return rows


async def route(text, backend):
    intent = classify_user_message(text)
    if intent.intent != ConversationIntent.MATH_PROBLEM:
        return "chat"
    constraint = evaluate_constraints(text)
    response = boundary_response(constraint)
    if not response or derivative_question_receipt(text) or await rational_equation_receipt(text, backend):
        return "local"
    return "parse" if "解析" in response else "scope"


def turn(ws, sid, seq, cmd, payload):
    start = time.perf_counter()
    frames = _send(ws, sid, cmd, f"{sid}-{seq}", payload)
    v = _turn_view(frames)
    elapsed = round(1000*(time.perf_counter() - start), 2)
    if v["text"] and v["terminal_type"] in ("assistant_complete", "assistant_partial"):
        for did in set(v["deliveries"]):
            ws.send_json({"type": "delivery_presented", "delivery_id": did})
    return dict(command=cmd, text=v["text"], elapsed_ms=elapsed, actions=v["actions"],
                errors=v["errors"], status=v["status"], blocked=bool(BLOCK.search(v["text"])))


def run():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--modes", default="direct,hint,solution,check")
    opts = parser.parse_args()
    opts.output.mkdir(parents=True, exist_ok=True)
    frozen = json.loads((ROOT/"seen.json").read_text(encoding="utf-8"))
    assert len(frozen["items"]) == 42
    backend = InProcessVerificationBackend()
    notes = asyncio.run(notation(backend))
    routes = {q["id"]: asyncio.run(route(q["text"], backend)) for q in frozen["items"]}
    rows = []
    summary = {"notation_matches": sum(r["match"] for r in notes), "notation_n": len(notes),
               "function_boundaries": sum(x in ("scope", "parse") for x in routes.values())}
    with tempfile.TemporaryDirectory() as d, _client(Path(d)/"offline.db", None) as client:
        for mode in opts.modes.split(",") + ["negative"]:
            items = frozen["items"] if mode != "negative" else [dict(id=f"neg-{i}",text=t) for i,t in enumerate(NEGATIVE)]
            times = []
            for q in items:
                sid = f"hs-{mode}-{q['id']}"
                with client.websocket_connect("/api/v2/math-tutor/ws") as ws:
                    turns = [turn(ws, sid, 0, "send_message", {"text": q["text"]})]
                if cmd := MODES.get(mode):
                    with client.websocket_connect("/api/v2/math-tutor/ws") as ws:
                        turns.append(turn(ws, sid, 1, cmd, {"text": "请检查我的推导，我还没写第一步。"} if mode == "check" else {}))
                times.append(turns[-1]["elapsed_ms"])
                rows.append(dict(mode=mode, id=q["id"], turns=turns))
            final = [r["turns"][-1] for r in rows if r["mode"] == mode]
            summary[mode] = dict(n=len(final), boundary=sum(r["blocked"] for r in final),
                                 incomplete=sum(r["status"] != "COMPLETED" or not r["text"] for r in final),
                                 p50_ms=statistics.median(times), p95_ms=sorted(times)[math.ceil(.95*len(times))-1])
            print(mode, summary[mode], flush=True)
    for name, data in dict(summary=summary, routes=routes, notation=notes, turns=rows).items():
        (opts.output/f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(summary)


if __name__ == "__main__":
    run()
