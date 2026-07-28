"""
Central, typed view of the runtime configuration.

Locally these come from the environment (run.sh sources creds from a .env file);
on Azure App Service they come from app settings.  ``python-dotenv``'s
``load_dotenv()`` is a no-op when no ``.env`` file is present, so the same code
path works in both environments.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from os import environ

try:  # dotenv is optional; no-op without a file
    from dotenv import load_dotenv

    load_dotenv()
except Exception:  # pragma: no cover
    pass


def _optional(name: str, fallback: str = "") -> str:
    value = environ.get(name)
    return value.strip() if value and value.strip() != "" else fallback


def _first(*names: str, fallback: str = "") -> str:
    """Return the first non-empty env var among *names* (creds have two spellings)."""
    for name in names:
        value = environ.get(name)
        if value and value.strip() != "":
            return value.strip()
    return fallback


@dataclass(frozen=True)
class AppConfig:
    port: int
    node_env: str

    # Async/proactive pattern — ack <15s, run the long job out-of-band, reply proactively.
    async_mode: bool

    # Stub backend delay (seconds). The default stub sleeps this long to simulate a
    # long-running agent before delivering the canned answer proactively.
    stub_delay_seconds: int

    # Bot channel auth (single-tenant Azure Bot).
    client_id: str
    tenant_id: str
    client_secret: str

    # Durable proactive store (Azure Blob Storage, keyless via managed identity).
    azure_storage_blob_endpoint: str
    azure_client_id: str  # UAMI client ID for ManagedIdentityCredential
    state_container_name: str

    # --- User identity / On-Behalf-Of (OBO) — OFF by default ------------------
    # When OBO_ENABLED=true, the message route requires Teams SSO and the agent
    # resolves the signed-in user's identity (Microsoft Graph) and, when a BACKEND
    # connection is configured, a delegated On-Behalf-Of token for the backend's
    # own API audience. All fields default off/empty so the async POC is unchanged.
    # See docs/user-identity-obo.md. These are last (and defaulted) so existing
    # AppConfig(...) call sites keep working unchanged.
    obo_enabled: bool = False
    graph_oauth_connection: str = "GRAPH"  # Azure Bot OAuth connection (Entra ID v2)
    graph_scopes: list[str] = field(default_factory=lambda: ["User.Read"])
    backend_oauth_connection: str = ""  # 2nd Azure Bot OAuth connection scoped to the backend API
    backend_api_scope: str = ""  # e.g. api://<backend-app-id>/access_as_user


def _load() -> AppConfig:
    return AppConfig(
        port=int(environ.get("PORT", "3978")),
        node_env=_optional("NODE_ENV", "development"),
        async_mode=_optional("ASYNC_MODE", "true").lower() == "true",
        stub_delay_seconds=int(environ.get("STUB_DELAY_SECONDS", "30")),
        client_id=_first("clientId", "CLIENT_ID"),
        tenant_id=_first("tenantId", "TENANT_ID"),
        client_secret=_first("clientSecret", "CLIENT_SECRET"),
        azure_storage_blob_endpoint=_optional("AZURE_STORAGE_BLOB_ENDPOINT"),
        azure_client_id=_optional("AZURE_CLIENT_ID"),
        state_container_name=_optional("STATE_CONTAINER_NAME", "bot-state"),
        obo_enabled=_optional("OBO_ENABLED", "false").lower() == "true",
        graph_oauth_connection=_optional("GRAPH_OAUTH_CONNECTION", "GRAPH"),
        graph_scopes=[
            s for s in _optional("GRAPH_SCOPES", "User.Read").replace(",", " ").split() if s
        ],
        backend_oauth_connection=_optional("BACKEND_OAUTH_CONNECTION", ""),
        backend_api_scope=_optional("BACKEND_API_SCOPE", ""),
    )


config = _load()
