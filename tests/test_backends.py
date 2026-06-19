"""Backend seam contract — every backend must honour the ``AIBackend`` protocol
(``async def respond(conversation_key, user_text) -> str``).

These run with the stub at zero delay so they execute instantly.  Anyone
swapping in a real backend can keep these as a structural conformance check.
"""

import inspect

from backends import StubBackend, create_backend
from config import AppConfig


def _cfg(stub_delay_seconds: int = 0) -> AppConfig:
    return AppConfig(
        port=3978,
        node_env="test",
        async_mode=True,
        stub_delay_seconds=stub_delay_seconds,
        client_id="id",
        tenant_id="tenant",
        client_secret="secret",
        azure_storage_blob_endpoint="",
        azure_client_id="",
        state_container_name="bot-state",
    )


async def test_stub_returns_string_echoing_user_text():
    backend = StubBackend(delay_seconds=0)
    out = await backend.respond("conv-1", "hello world")
    assert isinstance(out, str)
    assert "hello world" in out


async def test_stub_tracks_per_conversation_turn_counter():
    backend = StubBackend(delay_seconds=0)
    await backend.respond("conv-1", "first")
    second = await backend.respond("conv-1", "second")
    assert "turn 2" in second
    other = await backend.respond("conv-2", "first")
    assert "turn 1" in other


def test_create_backend_satisfies_protocol():
    backend = create_backend(_cfg(stub_delay_seconds=0))
    # AIBackend is a structural (duck-typed) Protocol: conformance == having an
    # awaitable ``respond(conversation_key, user_text)``.
    assert hasattr(backend, "respond")
    assert inspect.iscoroutinefunction(backend.respond)
