"""
The backend seam — the single boundary between the Teams surface and whatever
produces answers.

The Teams layer imports ONLY the ``AIBackend`` protocol, so swapping backends
requires zero edits there.

This starter ships a single **inline stub** backend that simulates a long-running
agent with ``asyncio.sleep`` and returns a canned answer.  It proves the
async/proactive pattern end-to-end in one process, with no external dependencies.

## ──────────────────────────────────────────────────────────────────────────────
## REPLACE WITH YOUR REAL LONG-RUNNING AGENT
## ──────────────────────────────────────────────────────────────────────────────
## To wire your own backend:
##   1. Create a class that satisfies the ``AIBackend`` protocol (implement
##      ``async def respond(self, conversation_key, user_text) -> str``).
##   2. Update ``create_backend()`` below to instantiate your class instead of
##      (or alongside) ``StubBackend``.
## Everything else — the ack, the proactive delivery, the Teams/M365 Copilot
## surfaces — stays exactly the same.
## ──────────────────────────────────────────────────────────────────────────────
"""

from __future__ import annotations

import asyncio
import time
from typing import Protocol

from config import AppConfig
from obs import emit


class AIBackend(Protocol):
    """Produce the assistant reply for a single user turn."""

    async def respond(self, conversation_key: str, user_text: str) -> str: ...


class StubBackend:
    """In-process stub that simulates a long-running agent.

    Sleeps for ``delay_seconds`` (default 30 s) then returns a canned answer.
    Keeps a per-conversation turn counter so multi-turn behaviour is observable
    without any real inference.
    """

    def __init__(self, delay_seconds: int = 30) -> None:
        self._delay = delay_seconds
        self._turns: dict[str, int] = {}

    async def respond(self, conversation_key: str, user_text: str) -> str:
        turn = self._turns.get(conversation_key, 0) + 1
        self._turns[conversation_key] = turn

        started = time.monotonic()
        emit(
            "backend.request",
            correlation_id=conversation_key,
            meta={"delaySeconds": self._delay},
        )

        # Simulate a long-running job (e.g. an inference call, an orchestration
        # pipeline, or a multi-step agentic workflow).
        await asyncio.sleep(self._delay)

        elapsed_ms = int((time.monotonic() - started) * 1000)
        emit(
            "backend.response",
            correlation_id=conversation_key,
            meta={"elapsedMs": elapsed_ms},
        )

        return (
            f"✅ (stub backend · turn {turn} · {elapsed_ms} ms) "
            f'Your message was: "{user_text[:200]}"\n\n'
            f"_Replace this stub with your real long-running agent — "
            f"see ``backends.py`` for the swap instructions._"
        )


def create_backend(cfg: AppConfig) -> AIBackend:
    """Composition root — the only place that knows concrete backends (env-driven).

    Returns the inline ``StubBackend`` by default.  Update this function to
    instantiate your own backend class when you are ready to swap.
    """
    print(
        f"[backend] StubBackend (delay={cfg.stub_delay_seconds}s)"
    )
    return StubBackend(delay_seconds=cfg.stub_delay_seconds)
