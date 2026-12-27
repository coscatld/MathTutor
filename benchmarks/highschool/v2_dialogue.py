"""Exercise the actual bank and WebSocket entrypoints. Never export the exam text."""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import sys
import tempfile
from pathlib import Path

from mathtutor.application.verification_backend import InProcessVerificationBackend
from mathtutor.evaluation.tutor_multiturn import _client

from offline import turn

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "scripts"))
from benchmark_gaokao_route import load_input, route  # noqa: E402

BANK = "/api/v2/math-tutor/desktop/exercise-bank"
CASES = [("II", 53, "y=2x-2"), ("I", 70, "y=5x+2"), ("I", 80, "6/35")]
# Include a request, a genuine missing figure, malformed notation and ordinary chat.
CONTROLS = {
    "general_chat": ["你好，今天怎么样？", "1. 记得打扫房间", "如何配置模型？", "我想了解概率的历史"],
    "clarify": ["如图，求图中标记的角。", "1. 已知函数 f(x)=(x+1，求导数",
                "已知长方体的底面长宽分别为3和4，求体积。", "解方程 2x+="],
    "hint": ["曲线 y=x² 在点 (1,1) 处的切线方程，只给提示",
             "长方体的8个顶点中任取4个，求这四个点共面的概率，只要提示"],
    "solution": ["曲线 y=x² 在点 (1,1) 处的切线方程，给出完整解答",
                 "从长方体的8个顶点中任取4个，求这四个点共面的概率，请直接解答"],
}


def deliver(client, sid, text, commands=()):
    rows = []
    for seq, cmd in enumerate(("send_message", *commands)):
        with client.websocket_connect("/api/v2/math-tutor/ws") as ws:
            row = turn(ws, sid, seq, cmd, {"text": text} if not seq else {})
            row["sha256"] = hashlib.sha256(row["text"].encode()).hexdigest()
            rows.append(row)
    return rows


def probe(client, root):
    backend = InProcessVerificationBackend()
    data = {"public": [], "controls": [], "bank": []}
    for key, i, answer in CASES:
        file = key + "_Fill-in-the-Blank"
        year, q = next((y, t) for j, y, t in load_input(root, file) if j == i)
        rows = deliver(client, f"open-{i}", q, ["request_hint", "request_solution"])
        for row in rows:
            text = row.pop("text").replace("−", "-").replace(" ", "")
            row["contains_reference"] = answer in text
        data["public"].append(dict(source=file, index=i, year=year, turns=rows))
    for expected, prompts in CONTROLS.items():
        for i, prompt in enumerate(prompts):
            sid = f"control-{expected}-{i}"
            data["controls"].append(dict(id=sid, expected=expected, **asyncio.run(route(prompt, backend)),
                                         response=deliver(client, sid, prompt)[0]))
    res = client.get(f"{BANK}/high-school")
    res.raise_for_status()
    catalog = {r["id"]: r for r in res.json()["items"]}
    data["index_size"] = len(catalog)
    for item in json.loads((HERE / "seen.json").read_text(encoding="utf-8"))["items"]:
        uid = item["id"]
        res = client.get(f"{BANK}/questions/{uid}", params={"revision": catalog[uid]["revision"]})
        res.raise_for_status()
        opened = res.json()
        rows = deliver(client, f"bank-{uid}", opened["text"], ["request_hint", "request_solution"])
        for row in rows:
            row["nonempty"] = bool(row.pop("text"))
        data["bank"].append(dict(id=uid, stem_match=item["text"] == opened["text"],
                                 answer_fields=sorted(set(opened) & {"reference_answer", "answer",
                                                                    "checkpoint_answer", "explanation"}),
                                 turns=rows))
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory, _client(Path(directory)/"test.db", None) as c:
        report = probe(c, args.checkout)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
