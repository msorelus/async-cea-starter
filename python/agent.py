"""
The Teams / M365 Copilot surface — backend-agnostic.

Depends ONLY on the ``AIBackend`` protocol (no external AI imports).  Wires:
  * welcome on install (``membersAdded``)
  * every message → conversation key → backend, async/proactive when enabled
  * graceful error text on failure

The M365 Agents SDK for Python uses decorator-based routing
(``@app.activity(...)``), and route handlers take ``(context, state)``.
"""

from __future__ import annotations

from microsoft_agents.activity import ActivityTypes, ConversationUpdateTypes
from microsoft_agents.hosting.core import (
    AgentApplication,
    ApplicationOptions,
    TurnState,
)
from microsoft_agents.hosting.core.app.proactive import ProactiveOptions

from async_reply import handle_async_turn
from backends import AIBackend
from obs import emit

WELCOME_TEXT = " ".join(
    [
        "👋 Hi! I'm your async custom-engine agent.",
        "Ask me anything in plain language and I'll do my best to help.",
        "Long-running answers are acknowledged immediately and delivered",
        "proactively when ready.",
    ]
)

ERROR_TEXT = (
    "⚠️ Sorry — I hit a problem reaching my assistant just now. Please try again in a moment."
)

MAX_USER_TEXT = 16_000


def create_agent_app(
    *, adapter, client_id: str, backend: AIBackend, async_reply: bool = False, storage=None
) -> AgentApplication[TurnState]:
    """Build the ``AgentApplication`` with the given storage and backend.

    Parameters
    ----------
    storage:
        The ``Storage`` implementation used for the proactive conversation
        reference store.  Callers pass ``BlobStorage`` in production or
        ``MemoryStorage`` for local development.
    """
    options = ApplicationOptions(
        adapter=adapter,
        bot_app_id=client_id,
        storage=storage,
        proactive=ProactiveOptions(),
    )
    app: AgentApplication[TurnState] = AgentApplication(options=options)

    @app.conversation_update(ConversationUpdateTypes.MEMBERS_ADDED)
    async def on_members_added(context, _state):
        added = context.activity.members_added or []
        self_id = context.activity.recipient.id if context.activity.recipient else None
        bot_added = (
            any(m.id == self_id for m in added) if self_id else len(added) > 0
        )
        if bot_added:
            await context.send_activity(WELCOME_TEXT)

    @app.activity(ActivityTypes.message)
    async def on_message(context, _state):
        incoming = (context.activity.text or "").strip()
        if not incoming:
            return
        user_text = incoming[:MAX_USER_TEXT]

        key = conversation_key(context)

        emit(
            "inbound.received",
            correlation_id=key,
            meta={"surface": context.activity.channel_id or "unknown", "text": user_text[:80]},
        )

        if async_reply:
            await handle_async_turn(app, context, backend, key, user_text)
            return

        # Synchronous fallback (ASYNC_MODE off).
        try:
            answer = await backend.respond(key, user_text)
        except Exception as err:  # noqa: BLE001
            print(f"[agent] backend error: {err}")
            await context.send_activity(ERROR_TEXT)
            return
        await context.send_activity(answer or "(no response)")

    return app


def conversation_key(context) -> str:
    """Stable per-thread key — ``{channelId}/conversations/{conversation.id}``."""
    channel_id = context.activity.channel_id or "unknown"
    conversation_id = (
        context.activity.conversation.id if context.activity.conversation else "unknown"
    )
    return f"{channel_id}/conversations/{conversation_id}"
