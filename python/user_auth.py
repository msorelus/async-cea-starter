"""
User identity / On-Behalf-Of (OBO) — the "act as the signed-in user" module.

This is the opt-in answer to a common requirement: the long-running backend must
know *who* the Teams user is and act on downstream systems *as that user* — WITHOUT
ever handling the bot's client secret. The Microsoft 365 Agents SDK does this
natively with Microsoft Entra ID and Azure Bot Service:

  1. Teams single sign-on (SSO), declared per-route via ``auth_handlers=[...]``,
     returns the signed-in user's Microsoft Entra ID token. Azure Bot Service brokers
     the exchange; the agent never handles a raw credential.
  2. ``app.auth.get_token(context, "<connection>")`` returns a delegated token scoped
     to an Azure Bot OAuth connection. The GRAPH connection yields a Microsoft Graph
     token (to confirm the user's identity via ``/me``).
  3. A second Azure Bot OAuth connection (BACKEND), scoped to the backend's own API
     (``api://<backend-app-id>/access_as_user``), yields a delegated On-Behalf-Of
     token for the backend audience. Azure Bot Service performs the OBO exchange
     exactly as it does for Graph, so ``get_token(BACKEND)`` returns a real, short-
     lived, user-scoped bearer to forward as ``Authorization: Bearer`` — the bot's
     client secret never crosses the boundary.

Everything here is inert unless ``OBO_ENABLED=true``; the async/proactive POC path
is untouched. See ``docs/user-identity-obo.md`` for the full setup and proof.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import aiohttp
from microsoft_agents.hosting.core import Storage
from microsoft_agents.hosting.core.app.oauth import Authorization, AuthHandler
from microsoft_agents.hosting.core.authorization import Connections

from config import AppConfig
from obs import emit

GRAPH_ME_URL = "https://graph.microsoft.com/v1.0/me"


@dataclass(frozen=True)
class UserIdentity:
    """The signed-in user's identity, resolved as the user (delegated), plus an
    optional On-Behalf-Of token minted for the backend's own API audience."""

    oid: str
    user_principal_name: str
    display_name: str
    mail: str
    backend_token: Optional[str] = None  # OBO bearer for BACKEND_API_SCOPE, if configured

    def redacted(self) -> dict:
        """A log/telemetry-safe view — identity claims only, never the raw token."""
        return {
            "oid": self.oid,
            "upn": self.user_principal_name,
            "name": self.display_name,
            "backend_token": "present" if self.backend_token else "none",
        }


def build_authorization(
    cfg: AppConfig, connection_manager: Connections, storage: Storage
) -> Optional[Authorization]:
    """Build the Authorization manager with a Graph handler and, optionally, a
    BACKEND handler.

    Returns ``None`` when OBO is disabled so the caller leaves the app auth-less
    (identical to the existing POC).
    """
    if not cfg.obo_enabled:
        return None

    graph_handler = AuthHandler(
        name=cfg.graph_oauth_connection,
        # The Azure Bot OAuth connection (Microsoft Entra ID v2) configured in the
        # Azure portal with the delegated Microsoft Graph scopes.
        abs_oauth_connection_name=cfg.graph_oauth_connection,
        auth_type="UserAuthorization",
        scopes=cfg.graph_scopes,
    )
    auth_handlers = {cfg.graph_oauth_connection: graph_handler}

    # Optional second Azure Bot OAuth connection scoped to the backend's own API
    # audience. When present, Teams SSO silently signs it in too, so a real backend-
    # audience OBO bearer is cached alongside the Graph token.
    if cfg.backend_oauth_connection:
        backend_handler = AuthHandler(
            name=cfg.backend_oauth_connection,
            abs_oauth_connection_name=cfg.backend_oauth_connection,
            auth_type="UserAuthorization",
            scopes=[cfg.backend_api_scope] if cfg.backend_api_scope else [],
        )
        auth_handlers[cfg.backend_oauth_connection] = backend_handler

    return Authorization(
        storage=storage,
        connection_manager=connection_manager,
        auth_handlers=auth_handlers,
        auto_sign_in=False,
    )


async def resolve_identity(app, cfg: AppConfig, context) -> Optional[UserIdentity]:
    """Resolve the signed-in user by calling Microsoft Graph ``/me`` as that user.

    The route-level ``auth_handlers`` already drove Teams SSO, so by the time the
    handler body runs a delegated Graph token is cached (and, when a BACKEND
    connection is configured, a backend-audience token too). Returns ``None`` if no
    token is available yet (sign-in still in progress) or on a Graph failure — the
    caller degrades gracefully to an anonymous turn.
    """
    handler_id = cfg.graph_oauth_connection

    token_response = await app.auth.get_token(context, handler_id)
    graph_token = getattr(token_response, "token", None)
    if not graph_token:
        emit("identity.pending", meta={"handler": handler_id})
        return None

    profile = await _graph_me(graph_token)
    if profile is None:
        return None

    backend_token = await _resolve_backend_token(app, cfg, context)

    identity = UserIdentity(
        oid=profile.get("id", ""),
        user_principal_name=profile.get("userPrincipalName", ""),
        display_name=profile.get("displayName", ""),
        mail=profile.get("mail") or profile.get("userPrincipalName", ""),
        backend_token=backend_token,
    )
    emit("identity.resolved", meta=identity.redacted())
    return identity


async def _graph_me(graph_token: str) -> Optional[dict]:
    """Call Graph ``/me`` with the user's delegated token — the proof of act-as-user."""
    headers = {"Authorization": f"Bearer {graph_token}"}
    timeout = aiohttp.ClientTimeout(total=15)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(GRAPH_ME_URL, headers=headers) as res:
                if res.status != 200:
                    emit("identity.graph_error", status="error", meta={"http": res.status})
                    print(f"[user_auth] Graph /me returned HTTP {res.status}")
                    return None
                return await res.json()
    except Exception as err:
        # Identity resolution must never crash a turn — degrade to anonymous.
        emit("identity.graph_error", status="error", meta={"message": str(err)})
        print(f"[user_auth] Graph /me call failed: {err}")
        return None


async def _resolve_backend_token(app, cfg: AppConfig, context) -> Optional[str]:
    """Return a real user token for the backend's own API audience, or ``None``.

    Reads the backend-audience token cached by the second Azure Bot OAuth connection
    (``BACKEND_OAUTH_CONNECTION``). Azure Bot Service brokered the SSO->OBO exchange
    when the route signed that handler in; here we just read it back. Best-effort: a
    missing token degrades the turn to identity claims only, never breaks it.
    """
    if not cfg.backend_oauth_connection:
        return None
    handler_id = cfg.backend_oauth_connection
    try:
        token_response = await app.auth.get_token(context, handler_id)
        token = getattr(token_response, "token", None)
        if token:
            emit(
                "identity.backend_token",
                meta={"handler": handler_id, "audience": cfg.backend_api_scope},
            )
        else:
            emit("identity.backend_pending", meta={"handler": handler_id})
        return token
    except Exception as err:
        # Backend token is best-effort in the proof — never break the turn.
        emit("identity.backend_error", status="error", meta={"message": str(err)})
        print(f"[user_auth] backend token via connection '{handler_id}' failed: {err}")
        return None
