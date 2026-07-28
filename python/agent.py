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
from backends import AIBackend, call_backend
from config import config
from obs import emit
from user_auth import resolve_identity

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
    *, adapter, client_id: str, backend: AIBackend, async_reply: bool = False, storage=None,
    authorization=None,
) -> AgentApplication[TurnState]:
    """Build the ``AgentApplication`` with the given storage and backend.

    Parameters
    ----------
    storage:
        The ``Storage`` implementation used for the proactive conversation
        reference store.  Callers pass ``BlobStorage`` in production or
        ``MemoryStorage`` for local development.
    authorization:
        Optional ``Authorization`` manager. When provided (OBO enabled), the
        message route requires Teams SSO and the agent resolves the signed-in
        user's identity. When ``None`` (the default), the route is unauthenticated
        exactly as before.
    """
    options = ApplicationOptions(
        adapter=adapter,
        bot_app_id=client_id,
        storage=storage,
        proactive=ProactiveOptions(),
    )
    app: AgentApplication[TurnState] = AgentApplication(
        options=options, authorization=authorization
    )

    # When Authorization is wired, the message route requires Teams SSO for these
    # handlers before it runs — that is what yields the user's delegated tokens. A
    # BACKEND connection, when configured, is signed in silently too, so a real
    # backend-audience OBO bearer is cached alongside the Graph token.
    if authorization is not None:
        message_auth_handlers = [config.graph_oauth_connection]
        if config.backend_oauth_connection:
            message_auth_handlers.append(config.backend_oauth_connection)
    else:
        message_auth_handlers = None

    @app.conversation_update(ConversationUpdateTypes.MEMBERS_ADDED)
    async def on_members_added(context, _state):
        added = context.activity.members_added or []
        self_id = context.activity.recipient.id if context.activity.recipient else None
        bot_added = (
            any(m.id == self_id for m in added) if self_id else len(added) > 0
        )
        if bot_added:
            await context.send_activity(WELCOME_TEXT)

    @app.activity(ActivityTypes.message, auth_handlers=message_auth_handlers)
    async def on_message(context, _state):
        incoming = (context.activity.text or "").strip()
        if not incoming:
            return
        user_text = incoming[:MAX_USER_TEXT]

        key = conversation_key(context)

        # Resolve the signed-in user (delegated, via Teams SSO + Graph /me) and, if a
        # BACKEND connection is configured, an On-Behalf-Of bearer for it. Best-effort:
        # a failure degrades to an anonymous turn rather than breaking the conversation.
        identity = None
        if authorization is not None:
            identity = await resolve_identity(app, config, context)

        emit(
            "inbound.received",
            correlation_id=key,
            meta={"surface": context.activity.channel_id or "unknown", "text": user_text[:80]},
        )

        if async_reply:
            await handle_async_turn(app, context, backend, key, user_text, identity)
            return

        # Synchronous fallback (ASYNC_MODE off).
        try:
            answer = await call_backend(backend, key, user_text, identity)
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
