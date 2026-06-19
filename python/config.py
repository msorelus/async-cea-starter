"""
Central, typed view of the runtime configuration.

Locally these come from the environment (run.sh sources creds from a .env file);
on Azure App Service they come from app settings.  ``python-dotenv``'s
``load_dotenv()`` is a no-op when no ``.env`` file is present, so the same code
path works in both environments.
"""

from __future__ import annotations

from dataclasses import dataclass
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
    )


config = _load()
