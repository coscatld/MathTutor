"""Replay an ordered conversation from a read-only SQLite copy with a local tutor.

    PYTHONPATH=src python scripts/replay_turn.py --db path/to/math_tutor.db \
        --conversation <conversation_id> --turn <turn_id> [--output report.json]

Compare recorded actions including duplicates, verification counts, errors,
learning evidence and lifecycle. A missing historical journal is reported as
unknown. The report never includes message contents, answers or attachment IDs.
"""
import argparse
import json
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path

PAYLOAD_KEY = {"send_message": "text", "submit_problem": "text", "clarify_problem": "text",
               "clarify_attempt": "text", "submit_attempt": "answer"}


def projection(frames, trace):
    terminal = next((frame for frame in reversed(frames) if frame.get("event_type") in {
        "assistant_complete", "assistant_partial", "assistant_error"}), {})
    evidence = terminal.get("evidence_summary") or {}
    return {
        "status": trace["status"], "finish_reason": trace["finish_reason"], "error_code": trace["error_code"],
        "actions": [frame["payload"]["action"] for frame in frames if frame.get("payload", {}).get("action")]
                   if frames else None,
        "formulas": json.loads(trace["details"]).get("formulas"),
        "cycle_state": terminal.get("cycle_state"),
        "evidence": {key: evidence[key] for key in ("independent", "assisted", "post_solution", "diagnostic",
                     "ungradable") if key in evidence} or None,
    }


def load_turns(db: Path, conversation: str, until: str) -> list[dict]:
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        traces = {r["turn_id"]: r for r in conn.execute(
            "SELECT * FROM turn_traces WHERE conversation_id = ?", (conversation,))}
        journal = {r["request_id"]: json.loads(r["frames"]) for r in conn.execute(
            "SELECT request_id, frames FROM turn_requests WHERE conversation_id = ?", (conversation,))}
        students = conn.execute(
            "SELECT event_key, content FROM conversation_messages WHERE conversation_id = ? AND role = 'student' "
            "ORDER BY created_at, rowid", (conversation,)).fetchall()
        turns = []
        for row in students:
            turn_id = row["event_key"].removeprefix("student:")
            trace = traces.get(turn_id)
            if trace is None:
                continue
            frames = journal.get(turn_id, [])
            command = trace["command"] or "send_message"
            payload = {PAYLOAD_KEY[command]: row["content"]} if command in PAYLOAD_KEY else {}
            presented = any(conn.execute(
                "SELECT 1 FROM teaching_deliveries WHERE student_id=? AND delivery_id=? AND status='presented'",
                (trace["student_id"], f["delivery_id"])).fetchone() for f in frames if f.get("delivery_id"))
            turns.append({"turn_id": turn_id, "command": command, "payload": payload,
                          "presented": presented, "original": projection(frames, trace)})
            if turn_id == until:
                return turns
    raise SystemExit(f"turn {until} has no trace in conversation {conversation}")


def main() -> int:
    from mathtutor.evaluation.tutor_multiturn import _client, _send

    parser = argparse.ArgumentParser()
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--conversation", required=True)
    parser.add_argument("--turn", required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    turns = load_turns(args.db, args.conversation, args.turn)
    session = "replay"
    results = []
    with tempfile.TemporaryDirectory(prefix="mt-replay-") as tmp, \
            _client(Path(tmp) / "replay.db", None) as client, client.websocket_connect("/api/v2/math-tutor/ws") as ws:
        with closing(sqlite3.connect(Path(tmp) / "replay.db")) as conn:
            conn.row_factory = sqlite3.Row
            for index, turn in enumerate(turns):
                payload = dict(turn["payload"])
                if turn["command"] in {"accept_practice_offer", "decline_practice_offer"}:
                    offer = client.get(f"/api/v2/math-tutor/sessions/{session}").json().get("active_offer") or {}
                    payload["offer_id"] = offer.get("offer_id", "")
                key = f"replay-{index}"
                frames = _send(ws, session, turn["command"], key, payload)
                if turn["presented"]:
                    for delivery in {f.get("delivery_id") for f in frames} - {None}:
                        ws.send_json({"type": "delivery_presented", "delivery_id": delivery})
                original = turn["original"]
                trace = conn.execute("SELECT * FROM turn_traces WHERE conversation_id=? AND turn_id=?",
                                     (session, key)).fetchone()
                replayed = projection(frames, trace) if trace is not None else {}
                differences = [field for field, value in original.items() if value != replayed.get(field)]
                results.append({"turn_id": turn["turn_id"], "command": turn["command"], "original": original,
                                "replayed": replayed, "differences": differences,
                                "reproduced": not differences and original["actions"] is not None})
    target = results[-1]
    report = {"conversation": args.conversation, "turn": args.turn, "target_reproduced": target["reproduced"],
              "turns": results}
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
