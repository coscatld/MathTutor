"""MathTutor product WebSocket (design doc §13.1, §13.2, §16).

The ONLY student entry into the tutoring pipeline:

    WS connect → ws_require_student_owner (fail closed)
               → envelope allowlist validation
               → trusted MathTutorRequest
               → MathTutorController → typed events over the socket

No general turn runtime, no capability selection, no tool fields. The
general DeepTutor ``/ws`` surface is NOT part of the product app.
"""

from __future__ import annotations

import asyncio
import anyio
import json
import logging
import time
from mathtutor.application.tutor_runtime import TutorTurnResult, FinishReason, current_turn, record_turn
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from mathtutor.api.auth_deps import ws_require_student_owner
from mathtutor.pedagogy.events import StudentPublicEvent
from mathtutor.api.event_stream import MathTutorEventStream
from mathtutor.api.product_state import get_product_state
from mathtutor.application.controller import MathTutorRequest
from mathtutor.application.tutor_contracts import LEGACY_COMMAND_ALIASES
from mathtutor.application.message_projection import project_turn_error
from mathtutor.domain.hashing import content_hash
from mathtutor.repositories.conversation_repository import message_id_for
from mathtutor.application.conversation_scope import reset_document_scope, set_document_scope
from mathtutor.application.verification_notice import parse_continuation_context, verification_notice_fields
from mathtutor.security.allowlist import (
    SecurityViolationError,
    validate_client_envelope,
)

router = APIRouter()
logger = logging.getLogger(__name__)


def _to_student_frame(event: Any) -> dict[str, Any]:
    """Project a MathTutor event onto the typed STUDENT public schema (Phase 3E).

    The student serializer accepts only StudentPublicEvent — internal
    solver/model/tool traces have no path through this function. The wire
    shape structurally excludes candidate/verification/trace fields.
    """
    from mathtutor.pedagogy.events import (
        StudentPublicEvent,
        build_student_extra,
    )

    metadata = event.metadata or {}
    if event.type == "error":
        return StudentPublicEvent(
            event_type="turn_error",
            cycle_state=str(metadata.get("cycle_state", "")),
            cycle_state_version=int(metadata.get("cycle_state_version") or 0),
            payload={"error": project_turn_error(event.content), "error_code": metadata.get("error_code", "REQUEST_FAILED")},
        ).wire_dict()
    if event.type == "content":
        return StudentPublicEvent(
            event_type=str(metadata.get("event_type") or "tutor_action_committed"),
            cycle_id=str(metadata.get("cycle_id") or ""),
            cycle_state=str(metadata.get("cycle_state", "")),
            cycle_state_version=int(metadata.get("cycle_state_version") or 0),
            allowed_next_inputs=[str(x) for x in metadata.get("allowed_next_inputs") or []],
            payload={
                "action": str(metadata.get("action") or metadata.get("detail") or ""),
                "effective_assistance_level": int(metadata.get("effective_assistance_level") or 0),
                "student_message": str(event.content or ""),
                "trigger_command": str(metadata.get("trigger_command") or ""),
                # Structured problem surface (student-safe fields only).
                "problem_latex": str(metadata.get("problem_latex") or ""),
                "problem_type": str(metadata.get("problem_type") or ""),
                **verification_notice_fields(metadata),
            },
            # Phase 5 public projections ONLY — every other metadata key
            # (internal fields included) is structurally dropped.
            extra=build_student_extra(metadata),
        ).wire_dict()
    # Non-student event types never reach the student channel.
    return StudentPublicEvent(event_type="turn_error", payload={"error": "internal event dropped"}).wire_dict()


# Per-connection application buffers. Transport frame limits remain an ASGI
# server concern; oversized frames are rejected before JSON parsing/admission.
INCOMING_CAPACITY = 16
OUTGOING_CAPACITY = 32
MAX_INCOMING_CHARS = 65_536
MAX_OUTGOING_CHARS = 262_144
SEND_TIMEOUT_SECONDS = 2.0
CLOSE_TIMEOUT_SECONDS = 1.0


@router.websocket("/ws")
async def math_tutor_websocket(ws: WebSocket) -> None:
    owner = await ws_require_student_owner(ws)
    if owner is None:
        return

    await ws.accept()
    state = get_product_state()
    closed = False
    active_task: asyncio.Task | None = None
    request_task: asyncio.Task | None = None
    active_conversation = ""
    cancel_requested = False
    incoming: asyncio.Queue[str | None] = asyncio.Queue(maxsize=INCOMING_CAPACITY)
    outgoing: asyncio.Queue[str] = asyncio.Queue(maxsize=OUTGOING_CAPACITY)
    admitted: dict[tuple[str, str], str] = {}
    disconnect_reason = FinishReason.STREAM_INTERRUPTED
    close_code, close_reason = 1000, ""
    writer: asyncio.Task | None = None

    def stop_connection(code=1013, reason="Connection overloaded; reconnect and retry the same request ID"):
        nonlocal closed, close_code, close_reason
        if closed:
            return
        closed, close_code, close_reason = True, code, reason
        # Dropped buffered requests were never claimed by the durable journal.
        # Reconnection reuses request IDs; a claimed request replays its result.
        while not incoming.empty():
            incoming.get_nowait()
        incoming.put_nowait(None)
        admitted.clear()
        if active_task is not None and not active_task.done():
            active_task.cancel()
        elif request_task is not None and not request_task.done():
            request_task.cancel()
        if writer is not None and writer is not asyncio.current_task() and not writer.done():
            writer.cancel()

    def set_active(task, conversation_id):
        nonlocal active_task
        active_task = task
        if task is not None and cancel_requested:
            # The run coroutine must enter its try/finally before cancellation,
            # so it closes the event stream and persists a CANCELLED receipt.
            asyncio.get_running_loop().call_soon(task.cancel)

    async def write_messages():
        try:
            while not closed:
                text = await outgoing.get()
                await asyncio.wait_for(ws.send_text(text), SEND_TIMEOUT_SECONDS)
        except asyncio.CancelledError:
            raise
        except Exception:
            stop_connection()
        finally:
            with anyio.move_on_after(CLOSE_TIMEOUT_SECONDS, shield=True):
                try:
                    await ws.close(code=close_code, reason=close_reason)
                except (WebSocketDisconnect, RuntimeError, OSError):
                    pass

    writer = asyncio.create_task(write_messages(), name="math-tutor-ws-writer")

    async def safe_send(data: dict[str, Any]) -> None:
        # Never wait for a socket or queue slot in the sole reader. A stalled
        # client gets one bounded writer and a bounded close, not extra tasks.
        if closed:
            return
        text = json.dumps(data, ensure_ascii=False, default=str)
        if len(text) > MAX_OUTGOING_CHARS:
            stop_connection(reason="Response exceeds connection buffer limit; reconnect to resync")
            return
        try:
            outgoing.put_nowait(text)
        except asyncio.QueueFull:
            stop_connection()

    def envelope_for(raw):
        try:
            value = json.loads(raw)
            return validate_client_envelope(value)
        except (ValueError, SecurityViolationError):
            return {}

    def conversation_for(raw):
        envelope = envelope_for(raw)
        return str(envelope.get("session_id") or "default")

    def admission_identity(raw):
        envelope = envelope_for(raw)
        key = envelope.get("request_id") or envelope.get("idempotency_key")
        if not key:
            return None, ""
        identity = (str(envelope.get("session_id") or "default"), key)
        canonical = _canonical_envelope(raw)
        fingerprint = content_hash({k: v for k, v in canonical.items()
                                    if k not in {"request_id", "idempotency_key"}})
        return identity, fingerprint

    async def reject(raw, code, message):
        envelope = envelope_for(raw)
        request_id = str(envelope.get("request_id") or envelope.get("idempotency_key") or "")
        await safe_send(StudentPublicEvent(event_type="assistant_error", payload={
            "turn_id": request_id + (":conflict" if code == "REQUEST_ID_CONFLICT" else ""), "conversation_id": str(envelope.get("session_id") or "default"),
            "status": "FAILED", "error_code": code, "error": message,
            "accepted": False, "retryable": True,
        }).wire_dict())

    async def discard_queued(conversation_id):
        kept, discarded = [], []
        while not incoming.empty():
            raw = incoming.get_nowait()
            (discarded if raw is not None and conversation_for(raw) == conversation_id else kept).append(raw)
        for raw in kept:
            incoming.put_nowait(raw)
        for raw in discarded:
            identity, _ = admission_identity(raw)
            admitted.pop(identity, None)
            await reject(raw, "REQUEST_CANCELLED_BEFORE_START", "已停止：这条排队请求尚未执行。如需继续，请重新发送。")
        return len(discarded)

    async def receive_messages() -> None:
        nonlocal disconnect_reason, cancel_requested
        try:
            while not closed:
                raw = await ws.receive_text()
                if len(raw) > MAX_INCOMING_CHARS:
                    # No unbounded echo/JSON parse of the oversized input.
                    await safe_send(StudentPublicEvent(event_type="turn_error", payload={
                        "error_code": "REQUEST_TOO_LARGE", "error": "消息过长，请缩短后重新发送。",
                    }).wire_dict())
                    stop_connection(1009, "Message exceeds application limit")
                    return
                try:
                    envelope = json.loads(raw)
                    if (isinstance(envelope, dict) and envelope.get("type") == "delivery_presented"
                            and set(envelope) == {"type", "delivery_id"}
                            and isinstance(envelope["delivery_id"], str) and len(envelope["delivery_id"]) <= 160):
                        # Owner-scoped repository lookup rejects another owner's
                        # receipt. Preserve the short owned SQLite write on exit.
                        receipt = asyncio.create_task(state.controller.mark_delivery(
                            owner.student_id, envelope["delivery_id"], "presented"),
                            name="delivery-presented")
                        try:
                            await asyncio.shield(receipt)
                        except asyncio.CancelledError:
                            with anyio.fail_after(5, shield=True):
                                await asyncio.shield(receipt)
                            raise
                        continue
                    validate_client_envelope(envelope)
                except (ValueError, SecurityViolationError):
                    envelope = {}
                if isinstance(envelope, dict) and envelope.get("command") == "cancel_turn":
                    requested = envelope.get("session_id")
                    if requested is not None and (not isinstance(requested, str) or not requested or len(requested) > 160):
                        await reject(raw, "CANCEL_SESSION_MISMATCH", "停止请求的对话标识无效。")
                        continue
                    target = requested or active_conversation or "default"
                    if active_conversation and target != active_conversation:
                        await reject(raw, "CANCEL_SESSION_MISMATCH", "停止请求与当前生成的对话不一致。")
                        continue
                    discarded = await discard_queued(target)
                    if active_conversation:
                        disconnect_reason = FinishReason.USER_CANCELLED
                        cancel_requested = True
                        if active_task is not None and not active_task.done():
                            active_task.cancel()
                    elif not discarded:
                        await reject(raw, "CANCEL_NOT_RUNNING", "当前没有正在生成或排队的请求。")
                    continue
                identity, fingerprint = admission_identity(raw)
                if identity is not None and identity in admitted:
                    if admitted[identity] != fingerprint:
                        await reject(raw, "REQUEST_ID_CONFLICT", "同一个请求标识对应了不同内容，请重新发送。")
                    # A retry of an already buffered/running request shares its
                    # forthcoming receipt; it cannot fill the queue or be
                    # misreported as rejected when its original is accepted.
                    continue
                try:
                    incoming.put_nowait(raw)
                    if identity is not None:
                        admitted[identity] = fingerprint
                except asyncio.QueueFull:
                    await reject(raw, "REQUEST_QUEUE_FULL", "请求队列已满，这条请求尚未执行。请稍后重试。")
        except WebSocketDisconnect:
            stop_connection(1000, "")
        except (RuntimeError, KeyError):
            stop_connection(1003, "Unsupported websocket frame")
        finally:
            if not closed:
                try:
                    incoming.put_nowait(None)
                except asyncio.QueueFull:
                    pass

    reader = asyncio.create_task(receive_messages(), name="math-tutor-ws-reader")
    try:
        while not closed:
            raw = await incoming.get()
            if raw is None:
                break
            identity, _ = admission_identity(raw)
            user_message, session_id = await _normalize_message(raw, safe_send)
            if user_message is not None:
                session_id = session_id or "default"
                display_text, event_key = _message_projection(user_message)
                disconnect_reason = FinishReason.STREAM_INTERRUPTED
                cancel_requested = False
                active_conversation = session_id
                request_task = asyncio.create_task(_process_request(
                    state, owner, session_id, user_message, event_key, display_text,
                    safe_send, set_active, lambda: disconnect_reason), name="math-tutor-ws-request")
                try:
                    await request_task
                except asyncio.CancelledError:
                    if not closed:
                        raise
                finally:
                    active_conversation = ""
                    request_task = None
            admitted.pop(identity, None)
            await safe_send(StudentPublicEvent(event_type="turn_end", payload={"conversation_id": session_id}).wire_dict())
    except WebSocketDisconnect:
        stop_connection(1000, "")
    finally:
        with anyio.fail_after(5, shield=True):
            owned = {reader, writer}
            if active_task is not None:
                owned.add(active_task)
            if request_task is not None:
                owned.add(request_task)
            for task in owned:
                if not task.done():
                    task.cancel()
            results = await asyncio.gather(*owned, return_exceptions=True)
            from mathtutor.infrastructure.lifecycle_trace import trace
            for task, result in zip(owned, results):
                trace(id(state), "websocket_task_joined", owned_task=id(task),
                      error=result if isinstance(result, BaseException) else None)
                if isinstance(result, BaseException) and not isinstance(result, asyncio.CancelledError):
                    raise result


def _canonical_envelope(user_message: str) -> dict:
    try:
        envelope = json.loads(user_message)
    except ValueError:
        envelope = {"command": "send_message", "payload": {"text": user_message}}
    if not isinstance(envelope, dict):
        envelope = {"command": "send_message", "payload": {"text": user_message}}
    if envelope.get("protocol_version", 1) == 1:
        envelope["command"] = LEGACY_COMMAND_ALIASES.get(envelope.get("command"), envelope.get("command", "send_message"))
    return envelope


async def _process_request(state, owner, session_id, user_message, event_key,
                           display_text, send, set_active, cancellation_reason):
    """One serialized request, with durable approved-result replay."""
    journal = state.turn_requests
    key = (owner.student_id, session_id, event_key)
    envelope = _canonical_envelope(user_message)
    attachments = []
    ids = (envelope.get("payload") or {}).get("attachment_ids")
    if ids:
        from mathtutor.repositories.image_repository import public_image
        from mathtutor.infrastructure.generative_gateway import ModelRole
        from mathtutor.infrastructure.vision import supports_vision, VISION_UNSUPPORTED
        try:
            if envelope.get("command") != "send_message":
                raise ValueError("图片只能作为聊天消息附件发送")
            rows = await state.images.resolve(owner.student_id, ids)
            if not await supports_vision(state.gateway.provider_for(ModelRole.TUTOR_WRITER)):
                raise ValueError(VISION_UNSUPPORTED)
            attachments = [public_image(row) for row in rows]
        except ValueError as exc:
            await send(StudentPublicEvent(event_type="assistant_error", payload={
                "turn_id": event_key, "conversation_id": session_id,
                "status": "FAILED", "error": str(exc), "error_code": "IMAGE_INPUT_REJECTED",
            }).wire_dict())
            return
    fingerprint = content_hash({k: v for k, v in envelope.items()
                                if k not in {"request_id", "idempotency_key"}})
    async with journal.conversation(owner.student_id, session_id):
        conversation = await state.conversations.get(owner.student_id, session_id)
        if conversation and (conversation.get("trashed_at") or conversation.get("purged_at")):
            await send(StudentPublicEvent(event_type="assistant_error", payload={
                "turn_id": event_key, "conversation_id": session_id,
                "status": "FAILED", "error_code": "CONVERSATION_DELETED",
                "error": "对话已移入垃圾桶或已删除，请先恢复或新建对话。",
            }).wire_dict())
            return
        await state.conversations.ensure(owner.student_id, session_id)
        created, stored = await journal.claim(*key, fingerprint)
        recovery = None
        if not created:
            if stored["payload_hash"] != fingerprint:
                await send(StudentPublicEvent(event_type="assistant_error", payload={
                    "turn_id": f"{event_key}:conflict", "conversation_id": session_id,
                    "status": "FAILED", "error_code": "REQUEST_ID_CONFLICT",
                    "error": "同一个请求标识对应了不同内容，请重新发送。",
                }).wire_dict())
                return
            failed_or_interrupted = stored["status"] != "FINISHED" or any(
                frame["event_type"] in {"assistant_error", "assistant_partial"} for frame in stored["frames"])
            if failed_or_interrupted:
                cycle = await state.store.load(owner.student_id, session_id)
                context = await state.store.teaching.load(owner.student_id, cycle.cycle.cycle_id) if cycle else None
                checkpoint = (context or {}).get("pending_expression", {})
                if (checkpoint.get("request_id") == event_key and checkpoint.get("phase") != "done"
                        and checkpoint.get("cycle_version") == cycle.version
                        and checkpoint.get("command") in {"request_hint", "request_explanation", "request_example", "request_solution"}):
                    recovery = checkpoint
        image_retry = bool(attachments and not created and stored["status"] == "FINISHED"
            and any(f["event_type"] == "assistant_error" for f in stored["frames"])
            and not any(f["event_type"] == "assistant_delta" for f in stored["frames"]))
        if not created and recovery is None and not image_retry:
            frames = stored["frames"]
            if stored["status"] != "FINISHED":
                # A previous process stopped after claim. Do not replay effects.
                snapshots = [f["payload"] for f in frames if f["event_type"] == "assistant_delta"]
                text = snapshots[-1].get("student_message", "") if snapshots else ""
                recovered_notice = verification_notice_fields(snapshots[-1]) if snapshots else {}
                # The approved history snapshot is written before its frame.
                # A crash in that gap must not discard already saved content.
                messages = await state.conversations.messages(owner.student_id, session_id)
                saved = next((m for m in reversed(messages) if m.get("turn_id") == event_key and m["role"] == "tutor"), None)
                saved_notice = verification_notice_fields(saved.get("continuation_context")) if saved else {}
                if saved and (saved["content"] != text or saved_notice != recovered_notice):
                    text = saved["content"]
                    recovered_notice = saved_notice
                    frames = [*frames, StudentPublicEvent(event_type="assistant_delta", payload={
                        "turn_id": event_key, "conversation_id": session_id,
                        "message_id": saved["message_id"], "student_message": text,
                        "content_mode": "snapshot", "action": saved["action"],
                        "effective_assistance_level": saved["assistance_level"],
                        **recovered_notice,
                    }).wire_dict()]
                recovered = TutorTurnResult(turn_id=event_key, conversation_id=session_id)
                recovered.stop(FinishReason.STREAM_INTERRUPTED, text)
                if not text:
                    await state.conversations.save_turn_message(*key, role="error",
                        content="上次处理已中断；已保存的作答不会重复提交，请重新同步题目状态。",
                        status="FAILED", finish_reason=recovered.finish_reason.value)
                await state.conversations.finalize_turn(*key, status=recovered.status, finish_reason=recovered.finish_reason.value)
                frames = [*frames, StudentPublicEvent(
                    event_type="assistant_partial" if text else "assistant_error",
                    payload={**recovered.wire(), **recovered_notice, "error_code": "REQUEST_INTERRUPTED",
                             "error": "上次处理已中断；已保存的作答不会重复提交，请重新同步题目状态。"},
                ).wire_dict()]
                await journal.record(*key, frames, finished=True)
            for frame in frames:
                await send(frame)
            return

        frames = []

        async def publish(frame, *, finished=False):
            frames.append(frame)
            await journal.record(*key, frames, finished=finished)
            await send(frame)

        if not recovery:
            await state.conversations.append_message(owner.student_id, session_id,
                role="student", content=display_text, event_key=f"student:{event_key}", attachments=attachments)
        # Evidence keys are globally unique; a client key is only conversation-local.
        envelope["idempotency_key"] = content_hash({"owner": key[0], "conversation": key[1], "request": key[2]})
        from mathtutor.application.function_graph import summarize_graph_blocks
        request = MathTutorRequest(session_id=session_id,
            user_message=json.dumps(envelope, ensure_ascii=False), owner=owner,
            # Graph point data is for drawing only; models see a one-line placeholder.
            conversation_messages=tuple({**m, "content": summarize_graph_blocks(m.get("content", ""))}
                for m in await state.conversations.messages(owner.student_id, session_id)))
        stream = MathTutorEventStream()
        turn = TutorTurnResult(turn_id=event_key, conversation_id=session_id)
        started = time.monotonic()
        texts = [recovery["feedback"]] if recovery and recovery.get("feedback") else []
        error_text = ""
        display_action = ""
        display_level = 0

        budget_blocked = await _budget_exhausted(state, owner.student_id)

        async def run():
            token = None
            turn_token = current_turn.set(turn)
            from mathtutor.infrastructure.generative_gateway import model_calls_blocked
            blocked_token = model_calls_blocked.set(budget_blocked)
            try:
                if budget_blocked:
                    from mathtutor.application.tutor_runtime import note_turn
                    from mathtutor.infrastructure.cost_policy import BUDGET_NOTICE
                    note_turn(budget_blocked=True)
                    await stream.content(BUDGET_NOTICE, source="math_tutor", metadata={
                        "event_type": "tutor_message", "action": "TUTOR_CHAT", "effective_assistance_level": 0})
                if getattr(state, "knowledge", None):
                    document_ids = await state.knowledge.scope(owner.student_id, session_id)
                else:
                    document_ids = await state.conversations.document_ids(owner.student_id, session_id)
                    document_ids += [d.document_id for d in await state.documents.list_documents(owner.student_id) if d.is_global]
                token = set_document_scope(list(dict.fromkeys(document_ids)))
                if recovery:
                    await state.controller.recover_expression(request, recovery, stream)
                else:
                    await state.controller.run(request, stream)
            except asyncio.CancelledError:
                turn.stop(cancellation_reason(), "\n\n".join(texts) or getattr(turn, "knowledge_receipt_text", ""))
            except Exception:
                logger.exception("Tutor request failed conversation_id=%s", session_id)
                turn.stop(FinishReason.INTERNAL_ERROR, "\n\n".join(texts))
            finally:
                model_calls_blocked.reset(blocked_token)
                current_turn.reset(turn_token)
                if token is not None:
                    reset_document_scope(token)
                await stream.close()

        task = asyncio.create_task(run())
        set_active(task, session_id)
        try:
            await publish(StudentPublicEvent(event_type="assistant_start", payload={"turn_id": event_key, "conversation_id": session_id}).wire_dict())
            async for event in stream.subscribe():
                if (event.metadata or {}).get("event_type") == "tutor_preview":
                    # Verified sentences so far; the final content replaces them.
                    await publish(StudentPublicEvent(event_type="assistant_delta", payload={
                        "turn_id": event_key, "conversation_id": session_id,
                        "message_id": message_id_for(owner.student_id, session_id, f"tutor:{event_key}:result"),
                        "student_message": "\n\n".join([*texts, event.content]), "status": "STREAMING",
                        "content_mode": "snapshot", "action": display_action or "TUTOR_CHAT",
                        "effective_assistance_level": display_level}).wire_dict())
                    continue
                frame = _to_student_frame(event)
                payload = frame["payload"]
                payload.update(turn_id=event_key, conversation_id=session_id)
                is_content = frame["event_type"] in {"tutor_action_committed", "tutor_message"} and payload.get("student_message")
                if frame["event_type"] == "turn_error":
                    if error_text:
                        continue
                    error_text = payload["error"]
                    reason = (turn.finish_reason if turn.error_code and turn.error_code == payload.get("error_code")
                              else FinishReason.INTERNAL_ERROR)
                    turn.stop(reason, "\n\n".join(texts))
                    payload["message_id"] = message_id_for(owner.student_id, session_id, f"tutor:{event_key}:result")
                    await state.conversations.save_turn_message(*key,
                        role="tutor" if texts else "error", content="\n\n".join([*texts, error_text]),
                        status="FAILED", finish_reason=turn.finish_reason.value)
                if is_content:
                    unique = f"tutor:{event_key}:result"
                    payload.update(message_id=message_id_for(owner.student_id, session_id, unique),
                                   status="STREAMING", content_mode="snapshot")
                    texts.append(payload["student_message"])
                    payload["student_message"] = "\n\n".join(texts)
                    level = payload.get("effective_assistance_level", 0)
                    if not display_action or level > display_level:
                        display_action, display_level = payload.get("action", ""), level
                    # Store approved content before sending; wire and history IDs agree.
                    await state.conversations.save_turn_message(*key,
                        role="tutor", content=payload["student_message"], action=display_action,
                        assistance_level=display_level,
                        status="STREAMING",
                        continuation_context=getattr(turn, "continuation_context", ""))
                await publish(frame)
                if is_content:
                    exposure = (event.metadata or {}).get("discussion_exposure")
                    if exposure:
                        from mathtutor.application.discussion_notebook import record_solution
                        await record_solution(state.store.teaching, owner.student_id, *exposure, event_key)
                    await publish(StudentPublicEvent(event_type="assistant_delta", payload={
                        **payload, "action": display_action, "effective_assistance_level": display_level,
                    }).wire_dict())
            await task
        finally:
            if not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
            set_active(None, session_id)
        knowledge_receipt = getattr(turn, "knowledge_receipt_text", "")
        if not texts and knowledge_receipt:
            # Only the runtime's fixed, application-generated save/draft receipt
            # survives here; no unfinished model prose is ever published.
            texts.append(knowledge_receipt)
            await state.conversations.save_turn_message(*key, role="tutor", content=knowledge_receipt,
                status=turn.status, finish_reason=turn.finish_reason.value)
        turn.final_text = "\n\n".join(texts)
        if error_text:
            turn.stop(turn.finish_reason, turn.final_text)
            turn.final_text = "\n\n".join([*texts, error_text])
        if turn.partial and not turn.final_text:
            turn.status = "FAILED"
        await state.conversations.finalize_turn(*key, status=turn.status, finish_reason=turn.finish_reason.value)
        if not texts and not error_text and turn.status != "COMPLETED":
            error_text = "已停止生成。" if turn.status == "CANCELLED" else "这次回答未能生成，请重新同步后再试。"
            await state.conversations.save_turn_message(*key,
                role="error", content=error_text, status=turn.status,
                finish_reason=turn.finish_reason.value)
        turn.latency_ms = int((time.monotonic() - started) * 1000)
        cost_policy = getattr(state, "cost_policy", None)
        if cost_policy is not None:
            turn.estimated_cost = cost_policy.cost(turn.input_tokens, turn.output_tokens)
            if turn.estimated_cost is not None:
                turn.details = {**(getattr(turn, "details", None) or {}), "cost": turn.estimated_cost}
        record_turn(turn)
        traces = getattr(state, "turn_traces", None)
        if traces is not None:
            from mathtutor.application.tutor_runtime import trace_row
            try:
                await traces.record(trace_row(turn, student_id=owner.student_id,
                                              command=str(envelope.get("command", "")), frames=frames))
            except Exception:  # Diagnostics must never fail the student's turn.
                logger.exception("turn trace write failed conversation_id=%s", session_id)
        terminal = "assistant_complete" if turn.status == "COMPLETED" else "assistant_partial" if turn.partial else "assistant_error"
        from mathtutor.application.student_contract import session_contract
        contract = await session_contract(state.store, owner.student_id, await state.store.load(owner.student_id, session_id))
        await publish(StudentPublicEvent(event_type=terminal,
            cycle_id=contract["cycle_id"], cycle_state=contract["state"], cycle_state_version=contract["state_version"],
            problem_revision=contract["problem_revision"], allowed_actions=contract["allowed_actions"],
            allowed_next_inputs=contract["allowed_next_inputs"],
            **{key: contract[key] for key in ("teaching_plan", "problem_context", "evidence_summary", "active_offer", "diagnosis", "recovery_problem")},
            delivery_id=parse_continuation_context(getattr(turn, "continuation_context", "")).get("delivery_id"),
            payload={**turn.wire(), **verification_notice_fields(getattr(turn, "continuation_context", "")),
                     "error": error_text, "effective_assistance_level": contract["effective_assistance_level"]},
        ).wire_dict(), finished=True)
        if turn.status == "COMPLETED":
            active = await state.store.load(owner.student_id, session_id)
            context = await state.store.teaching.load(owner.student_id, active.cycle.cycle_id) if active else None
            if context and context.get("pending_expression", {}).get("request_id") == event_key:
                context["pending_expression"]["phase"] = "done"
                await state.store.teaching.save(owner.student_id, active.cycle.cycle_id, context)


async def _normalize_message(
    raw: str, safe_send: Any
) -> tuple[str | None, str]:
    """Parse + validate one WS frame; returns (user_message, session_id).

    A JSON object is validated against the envelope allowlist (§21/§23:
    identity, role, capability and tool keys are rejected); plain text enters
    the server-side Tutor intent router. Returns (None, "") when the
    frame was rejected (a student-schema error was already sent).
    """
    from mathtutor.pedagogy.events import StudentPublicEvent

    async def _reject(message: str) -> None:
        await safe_send(
            StudentPublicEvent(
                event_type="turn_error", payload={"error": message}
            ).wire_dict()
        )

    text = raw.strip()
    if not text:
        await _reject("Empty message.")
        return None, ""

    if not text.startswith("{"):
        return text, ""

    try:
        envelope = json.loads(text)
    except json.JSONDecodeError:
        await _reject("Invalid JSON.")
        return None, ""

    if not isinstance(envelope, dict):
        await _reject("Envelope must be a JSON object.")
        return None, ""

    try:
        validate_client_envelope(envelope)
    except SecurityViolationError as exc:
        await _reject(str(exc))
        return None, ""

    session_id = str(envelope.get("session_id") or "")
    return json.dumps(envelope, ensure_ascii=False), session_id


async def _budget_exhausted(state, student_id) -> bool:
    """Today's usage from the persisted traces against the user's budget."""
    policy, traces = getattr(state, "cost_policy", None), getattr(state, "turn_traces", None)
    if policy is None or traces is None or not state.gateway.configured_roles():
        return False
    start, end = policy.utc_day_bounds()
    usage = policy.usage_from_aggregate(
        await traces.usage_for_day(str(student_id), start=start, end=end),
        date=start,
    )
    return policy.over_budget(usage)


def _message_projection(user_message: str) -> tuple[str, str]:
    """Return safe visible text and a retry-stable event key."""
    try:
        envelope = json.loads(user_message)
    except (TypeError, json.JSONDecodeError):
        return user_message.strip(), str(uuid4())
    if not isinstance(envelope, dict):
        return user_message.strip(), str(uuid4())
    payload = envelope.get("payload")
    if not isinstance(payload, dict):
        payload = {}
    text = next((str(payload.get(key) or "").strip() for key in ("text", "answer") if str(payload.get(key) or "").strip()), "")
    command = str(envelope.get("command") or "")
    if command == "submit_attempt" and payload.get("choice_id") in {"A", "B", "C", "D"}:
        text = f"选择 {payload['choice_id']}"
    if envelope.get("protocol_version", 1) == 1:
        command = LEGACY_COMMAND_ALIASES.get(command, command)
    if not text and not payload.get("attachment_ids"):
        from mathtutor.application.message_projection import command_message_label
        text = command_message_label(command)
    key = str(envelope.get("request_id") or envelope.get("idempotency_key") or uuid4())
    return text, key


__all__ = ["router"]
