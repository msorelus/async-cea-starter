"""
Fire-and-forget observability seam.

No-op unless ``OBS_HUB_URL`` is set.  Keeps the async/proactive hot path clean —
never awaited, never throws, 500 ms timeout.  The observability dashboard is not
shipped with this starter kit; this module is retained so a recipient can plug in
their own telemetry sink without touching the core agent code.
"""

from __future__ import annotations

import asyncio
import time
from os import environ
from typing import Any, Optional

import aiohttp

_HUB = environ.get("OBS_HUB_URL")

_bg_tasks: "set[asyncio.Task]" = set()


async def _post(payload: dict[str, Any]) -> None:
    timeout = aiohttp.ClientTimeout(total=0.5)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            await session.post(f"{_HUB.rstrip('/')}/events", json=payload)
    except Exception:
        pass


def emit(
    stage: str,
    *,
    correlation_id: str = "unknown",
    status: str = "ok",
    meta: Optional[dict[str, Any]] = None,
) -> None:
    """Schedule a non-blocking POST to the OBS hub.  No-op unless OBS_HUB_URL is set."""
    if not _HUB:
        return
    payload = {
        "correlationId": correlation_id or "unknown",
        "stage": stage,
        "status": status,
        "ts": int(time.time() * 1000),
        "meta": meta or {},
    }
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    task = loop.create_task(_post(payload))
    _bg_tasks.add(task)
    task.add_done_callback(_bg_tasks.discard)
