"""Config contract: the two credential spellings and the documented defaults.

Regression guard for the live gotcha where the runtime expects camelCase
``clientId`` / ``tenantId`` / ``clientSecret`` (with UPPER_SNAKE fallbacks),
not the legacy Bot Framework ``MicrosoftAppId`` / ``MicrosoftAppPassword``.
"""

import config as config_mod


def test_creds_prefer_camelcase(monkeypatch):
    monkeypatch.setenv("clientId", "camel-id")
    monkeypatch.setenv("CLIENT_ID", "snake-id")
    cfg = config_mod._load()
    assert cfg.client_id == "camel-id"


def test_creds_fall_back_to_upper_snake(monkeypatch):
    monkeypatch.delenv("clientId", raising=False)
    monkeypatch.delenv("tenantId", raising=False)
    monkeypatch.delenv("clientSecret", raising=False)
    monkeypatch.setenv("CLIENT_ID", "snake-id")
    monkeypatch.setenv("TENANT_ID", "snake-tenant")
    monkeypatch.setenv("CLIENT_SECRET", "snake-secret")
    cfg = config_mod._load()
    assert (cfg.client_id, cfg.tenant_id, cfg.client_secret) == (
        "snake-id",
        "snake-tenant",
        "snake-secret",
    )


def test_defaults(monkeypatch):
    for name in ("PORT", "ASYNC_MODE", "STUB_DELAY_SECONDS", "STATE_CONTAINER_NAME"):
        monkeypatch.delenv(name, raising=False)
    cfg = config_mod._load()
    assert cfg.port == 3978
    assert cfg.async_mode is True
    assert cfg.stub_delay_seconds == 30
    assert cfg.state_container_name == "bot-state"


def test_async_mode_can_be_disabled(monkeypatch):
    monkeypatch.setenv("ASYNC_MODE", "false")
    assert config_mod._load().async_mode is False


def test_first_returns_fallback_when_all_empty(monkeypatch):
    monkeypatch.delenv("clientId", raising=False)
    monkeypatch.delenv("CLIENT_ID", raising=False)
    assert config_mod._first("clientId", "CLIENT_ID", fallback="none") == "none"
