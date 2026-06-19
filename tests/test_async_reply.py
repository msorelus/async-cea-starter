"""The core async/proactive contract — the heart of this starter.

Verifies the four-step pattern with lightweight fakes (no SDK, no network):
  1. ack inside the turn,
  2. persist the conversation reference,
  3. run the backend on a detached worker,
  4. deliver the final answer proactively into the same conversation.

Also covers the Teams-retry dedupe and the backend-error path.
"""

import asyncio

import async_reply


# --------------------------------------------------------------------------- #
# Fakes mirroring the surface ``handle_async_turn`` actually touches.
# --------------------------------------------------------------------------- #
class _Conversation:
    def __init__(self, conversation_id: str) -> None:
        self.id = conversation_id


class _Activity:
    def __init__(self, activity_id: str, conversation_id: str) -> None:
        self.id = activity_id
        self.conversation = _Conversation(conversation_id)


class FakeContext:
    def __init__(self, activity_id: str = "act-1", conversation_id: str = "conv-1") -> None:
        self.activity = _Activity(activity_id, conversation_id)
        self.sent: list[str] = []

    async def send_activity(self, text: str) -> None:
        self.sent.append(text)


class FakeProactive:
    def __init__(self) -> None:
        self.stored: list[str] = []
        self.delivered: list[tuple[str, list[str]]] = []

    async def store_conversation(self, context) -> None:
        self.stored.append(context.activity.conversation.id)

    async def continue_conversation(self, adapter, conversation_id, callback) -> None:
        ctx = FakeContext(conversation_id=conversation_id)
        await callback(ctx, None)
        self.delivered.append((conversation_id, ctx.sent))


class FakeApp:
    def __init__(self) -> None:
        self.proactive = FakeProactive()
        self.adapter = object()


class GoodBackend:
    async def respond(self, conversation_key: str, user_text: str) -> str:
        return f"final::{user_text}"


class BoomBackend:
    async def respond(self, conversation_key: str, user_text: str) -> str:
        raise RuntimeError("backend exploded")


async def _drain_workers() -> None:
    """Await every detached worker spawned by handle_async_turn."""
    pending = list(async_reply._bg_workers)
    if pending:
        await asyncio.gather(*pending)


def setup_function(_func) -> None:
    async_reply._seen.clear()
    async_reply._bg_workers.clear()


async def test_ack_then_proactive_final_answer():
    app = FakeApp()
    ctx = FakeContext()

    await async_reply.handle_async_turn(app, ctx, GoodBackend(), "key", "ping")

    # 1. Ack landed immediately, inside the turn.
    assert ctx.sent == [async_reply.ASYNC_ACK_TEXT]
    # 2. Conversation reference persisted for out-of-band delivery.
    assert app.proactive.stored == ["conv-1"]

    await _drain_workers()

    # 3 + 4. Final answer delivered proactively into the same conversation.
    assert app.proactive.delivered == [("conv-1", ["final::ping"])]


async def test_duplicate_activity_is_ignored():
    app = FakeApp()
    first = FakeContext(activity_id="dup")
    await async_reply.handle_async_turn(app, first, GoodBackend(), "key", "ping")
    await _drain_workers()

    # Teams retries the SAME activity id when the bot is slow to 200.
    retry = FakeContext(activity_id="dup")
    await async_reply.handle_async_turn(app, retry, GoodBackend(), "key", "ping")

    assert retry.sent == []  # no second ack
    assert app.proactive.stored == ["conv-1"]  # not stored twice


async def test_backend_error_delivers_error_text():
    app = FakeApp()
    ctx = FakeContext()

    await async_reply.handle_async_turn(app, ctx, BoomBackend(), "key", "ping")
    await _drain_workers()

    assert app.proactive.delivered == [("conv-1", [async_reply.ASYNC_ERROR_TEXT])]
