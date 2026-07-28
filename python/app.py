"""
Bootstrap / composition root for the Async CEA Starter.

Builds the bot channel auth (single-tenant Azure Bot) → MSAL connection manager
→ CloudAdapter, then the chosen backend and the Teams agent, and starts the
aiohttp host exposing POST /api/messages on PORT (default 3978).

Storage strategy:
  - When ``AZURE_STORAGE_BLOB_ENDPOINT`` is set, uses ``BlobStorage`` (durable,
    survives process restarts — the recommended production configuration).
  - Otherwise falls back to ``MemoryStorage`` (in-process only, suitable for
    local development and testing).

The three app keys (``agent_configuration``, ``agent_app``, ``adapter``) are
required by ``jwt_authorization_middleware`` and ``start_agent_process``.
"""

from __future__ import annotations

from aiohttp.web import (
    Application,
    Request,
    Response,
    json_response,
    middleware,
    run_app,
)
from microsoft_agents.authentication.msal import MsalConnectionManager
from microsoft_agents.hosting.aiohttp import (
    CloudAdapter,
    jwt_authorization_middleware,
    start_agent_process,
)
from microsoft_agents.hosting.core import AgentAuthConfiguration, MemoryStorage

from agent import create_agent_app
from backends import create_backend
from config import config
from user_auth import build_authorization

HEALTH_PATH = "/healthz"


@middleware
async def healthz_middleware(request: Request, handler):
    """Unauthenticated liveness probe.

    Runs BEFORE ``jwt_authorization_middleware`` so App Service / load-balancer
    health pings (which carry no ``Authorization`` header) get a 200 instead of
    the 401 the bot-channel auth middleware returns for anonymous requests.
    """
    if request.path == HEALTH_PATH:
        return json_response({"status": "ok"})
    return await handler(request)


def _build_storage():
    """Return BlobStorage when configured, otherwise MemoryStorage."""
    if config.azure_storage_blob_endpoint:
        try:
            from azure.identity.aio import ManagedIdentityCredential
            from microsoft_agents.storage.blob import BlobStorage, BlobStorageConfig

            credential = ManagedIdentityCredential(client_id=config.azure_client_id) if config.azure_client_id else ManagedIdentityCredential()
            blob_config = BlobStorageConfig(
                url=config.azure_storage_blob_endpoint,
                credential=credential,
                container_name=config.state_container_name,
            )
            print(f"[app] BlobStorage configured (endpoint={config.azure_storage_blob_endpoint})")
            return BlobStorage(blob_config)
        except ImportError:
            print("[app] BlobStorage packages not installed — falling back to MemoryStorage")
        except Exception as exc:
            print(f"[app] BlobStorage init failed ({exc}) — falling back to MemoryStorage")

    print("[app] Using MemoryStorage (in-process only)")
    return MemoryStorage()


def main() -> None:
    if not config.client_id or not config.tenant_id or not config.client_secret:
        raise SystemExit(
            "[app] missing bot creds — set clientId / tenantId / clientSecret "
            "(run.sh sources them from your .env file)."
        )

    # Single-tenant Azure Bot channel auth.
    auth = AgentAuthConfiguration(
        client_id=config.client_id,
        tenant_id=config.tenant_id,
        client_secret=config.client_secret,
    )
    connection_manager = MsalConnectionManager(
        connections_configurations={"SERVICE_CONNECTION": auth}
    )
    adapter = CloudAdapter(connection_manager=connection_manager)

    storage = _build_storage()
    backend = create_backend(config)

    # Opt-in user identity / OBO. Returns None (auth-less) unless OBO_ENABLED=true,
    # so the default async POC path is byte-for-byte unchanged.
    authorization = build_authorization(config, connection_manager, storage)
    if authorization is not None:
        print(
            "[app] OBO enabled — Teams SSO required on the message route "
            f"(graph={config.graph_oauth_connection}, "
            f"backend={config.backend_oauth_connection or '<none>'})."
        )

    app = create_agent_app(
        adapter=adapter,
        client_id=config.client_id,
        backend=backend,
        async_reply=config.async_mode,
        storage=storage,
        authorization=authorization,
    )

    async def messages(request: Request) -> Response:
        return await start_agent_process(request, app, adapter)

    async def health(_request: Request) -> Response:
        return json_response({"status": "ok"})

    web_app = Application(
        middlewares=[healthz_middleware, jwt_authorization_middleware]
    )
    web_app.router.add_post("/api/messages", messages)
    web_app.router.add_get(HEALTH_PATH, health)
    web_app["agent_configuration"] = auth
    web_app["agent_app"] = app
    web_app["adapter"] = adapter

    print(
        f"[app] Async CEA Starter running (port={config.port}, "
        f"async_mode={config.async_mode})."
    )
    run_app(web_app, host="0.0.0.0", port=config.port)


if __name__ == "__main__":
    main()
