"""Worked example: a generic HTTP backend for the Async CEA Starter.

Copy this file into ``python/`` (next to ``backends.py``), then point
``create_backend()`` at ``HttpBackend`` instead of ``StubBackend``.  It calls
any HTTP(S) inference / orchestration endpoint that returns JSON — Azure AI
Foundry, an Azure Machine Learning online endpoint, a self-hosted model server,
or a third-party cloud (AWS, Google Cloud) — so the same async/proactive
delivery path works regardless of where the model actually runs.

It depends only on ``aiohttp`` (already a kit dependency), so it adds no
packages.  Swap in a vendor SDK if you prefer.

Configuration (env locally; App Service settings in production — keep the API
key as a Key Vault reference, never inline):

  ============== ========= ====================================================
  Variable       Required  Meaning
  ============== ========= ====================================================
  BACKEND_URL    yes       Full URL of the POST endpoint to call.
  BACKEND_API_KEY no       Bearer token. Source from Key Vault in production.
  BACKEND_TIMEOUT_S no     Per-request timeout, seconds (default 120).
  ============== ========= ====================================================

This file lives under ``examples/`` so it stays OUT of the deployed zip (which
packages only ``python/``) until you intentionally adopt it.
"""

from __future__ import annotations

import asyncio
from os import environ


class HttpBackend:
    """Call a remote HTTP endpoint and return its answer text.

    Satisfies the ``AIBackend`` protocol from ``backends.py``::

        async def respond(self, conversation_key, user_text, identity=None) -> str

    When OBO is enabled, ``identity.backend_token`` is forwarded as the
    ``Authorization: Bearer`` so the backend acts as the signed-in user.
    """

    def __init__(
        self,
        url: str,
        api_key: str | None = None,
        timeout_seconds: float = 120.0,
    ) -> None:
        if not url:
            raise ValueError("HttpBackend requires a non-empty BACKEND_URL")
        self._url = url
        self._api_key = api_key
        self._timeout_seconds = timeout_seconds

    async def respond(
        self, conversation_key: str, user_text: str, identity=None
    ) -> str:
        # Imported lazily so the example file imports cleanly even where aiohttp
        # is not installed; the running kit always has aiohttp available.
        import aiohttp

        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"

        # Prefer the user's On-Behalf-Of bearer when present (OBO enabled — see
        # docs/user-identity-obo.md): the backend then validates a short-lived,
        # user-scoped token and acts AS the user. This overrides the static API-key
        # fallback set above; the bot's client secret is never forwarded.
        if identity is not None and getattr(identity, "backend_token", None):
            headers["Authorization"] = f"Bearer {identity.backend_token}"

        payload = {"conversationId": conversation_key, "input": user_text}
        if identity is not None:
            # Forward WHO the user is so the backend can authorize / personalize.
            payload["user"] = {
                "oid": identity.oid,
                "upn": identity.user_principal_name,
                "name": identity.display_name,
            }
        timeout = aiohttp.ClientTimeout(total=self._timeout_seconds)

        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(
                    self._url, json=payload, headers=headers
                ) as resp:
                    resp.raise_for_status()
                    data = await resp.json()
        except asyncio.TimeoutError as exc:
            raise RuntimeError(
                f"backend timed out after {self._timeout_seconds:.0f}s"
            ) from exc

        return _extract_answer(data)


def _extract_answer(data: object) -> str:
    """Pull answer text out of a few common JSON response shapes."""
    if isinstance(data, str):
        return data
    if not isinstance(data, dict):
        raise ValueError(f"unexpected response type: {type(data).__name__}")

    for key in ("answer", "output", "response", "text", "content"):
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            return value

    # OpenAI-style: choices[0].message.content
    choices = data.get("choices")
    if isinstance(choices, list) and choices:
        message = choices[0].get("message") or {}
        content = message.get("content")
        if isinstance(content, str) and content.strip():
            return content

    raise ValueError(f"could not find answer text in response keys: {sorted(data)[:8]}")


def create_http_backend() -> HttpBackend:
    """Build an ``HttpBackend`` from environment / App Service settings.

    In ``backends.py``, replace the body of ``create_backend()`` with::

        from http_backend import create_http_backend
        return create_http_backend()
    """
    return HttpBackend(
        url=environ.get("BACKEND_URL", ""),
        api_key=environ.get("BACKEND_API_KEY") or None,
        timeout_seconds=float(environ.get("BACKEND_TIMEOUT_S", "120")),
    )


if __name__ == "__main__":  # minimal manual smoke test
    async def _smoke() -> None:
        backend = create_http_backend()
        print(await backend.respond("local-smoke", "hello"))

    asyncio.run(_smoke())
