"""
The async/proactive long-running pattern — the core value of this starter kit.

  1. Ack inside the 15 s Teams turn budget (the handler returns HTTP 200 immediately).
  2. Persist the ConversationReference so we can reply out-of-band later.
  3. Run the long backend on a detached ``asyncio`` task (NOT awaited in the turn).
  4. When it returns, deliver the final answer proactively via the SAME adapter the
     host uses — landing it back in the original Teams / M365 Copilot thread.
"""

from __future__ import annotations

import asyncio
import time

from backends import call_backend
from obs import emit

ASYNC_ACK_TEXT = (
    "⏳ Working on that now — a full answer can take a few minutes. "
    "I'll post it right here as soon as it's ready, so feel free to keep working in the meantime."
)

ASYNC_ERROR_TEXT = (
    "⚠️ Sorry — something went wrong while preparing your answer. Please try again."
)

# Dedupe the Teams 15 s turn retry: Teams resends the SAME activity id when the
# bot doesn't return HTTP 200 fast enough.  We ack quickly so retries are
# unlikely, but this guards against a race.
_seen: dict[str, int] = {}
_SEEN_TTL_MS = 10 * 60_000
_SEEN_MAX = 10_000

# Keep strong refs to detached workers so they are not GC'd mid-flight.
_bg_workers: "set[asyncio.Task]" = set()


def _is_duplicate(activity_id: str) -> bool:
    now = int(time.time() * 1000)
    for key, at in list(_seen.items()):
        if now - at > _SEEN_TTL_MS:
            _seen.pop(key, None)
    if activity_id in _seen:
        return True
    _seen[activity_id] = now
    while len(_seen) > _SEEN_MAX:
        _seen.pop(next(iter(_seen)), None)
    return False


async def handle_async_turn(
    app, context, backend, conversation_key: str, user_text: str, identity=None
) -> None:
    turn_start = time.monotonic()
    activity_id = context.activity.id or f"{conversation_key}:{int(time.time() * 1000)}"

    if _is_duplicate(activity_id):
        print(f"[async] duplicate activity {activity_id} ignored (Teams retry)")
        return

    # 1. Fast ack — keeps the turn well under the 15 s timeout.
    await context.send_activity(ASYNC_ACK_TEXT)
    emit(
        "ack.sent",
        correlation_id=conversation_key,
        meta={"elapsedMs": int((time.monotonic() - turn_start) * 1000)},
    )

    # 2. Persist the conversation reference for out-of-band delivery.
    conversation_id = context.activity.conversation.id
    await app.proactive.store_conversation(context)
    emit("ref.stored", correlation_id=conversation_key)
    print(f"[async] stored conversation {conversation_id}; dispatching background worker")

    # 3. Kick the worker WITHOUT awaiting — the handler returns now, the turn
    #    completes with 200, and the long job runs detached.
    task = asyncio.create_task(
        _run_worker(
            app, backend, conversation_key, user_text, conversation_id, turn_start, identity
        )
    )
    _bg_workers.add(task)
    task.add_done_callback(_bg_workers.discard)


async def _run_worker(
    app, backend, conversation_key: str, user_text: str, conversation_id: str,
    turn_start: float, identity=None,
) -> None:
    started = time.monotonic()
    emit("worker.start", correlation_id=conversation_key)

    try:
        answer = await call_backend(backend, conversation_key, user_text, identity)
        print(
            f"[async] backend done after {int((time.monotonic() - started) * 1000)} ms; "
            "delivering proactively"
        )

        async def deliver(ctx, _state):
            await ctx.send_activity(answer)

        await app.proactive.continue_conversation(app.adapter, conversation_id, deliver)
        emit(
            "proactive.delivered",
            correlation_id=conversation_key,
            meta={"elapsedMs": int((time.monotonic() - turn_start) * 1000)},
        )
    except Exception as err:  # noqa: BLE001 — worker is the last line of defense
        print(f"[async] worker failed after {int((time.monotonic() - started) * 1000)} ms: {err}")
        emit(
            "worker.error",
            correlation_id=conversation_key,
            status="error",
            meta={"message": str(err)},
        )
        try:

            async def deliver_error(ctx, _state):
                await ctx.send_activity(ASYNC_ERROR_TEXT)

            await app.proactive.continue_conversation(app.adapter, conversation_id, deliver_error)
            emit("proactive.error", correlation_id=conversation_key, status="error")
        except Exception as deliver_err:  # noqa: BLE001
            print(f"[async] failed to deliver error message: {deliver_err}")
