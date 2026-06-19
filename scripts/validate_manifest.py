#!/usr/bin/env python3
"""Lightweight structural check for the dual-surface Teams manifest.

This is not full JSON-schema validation (that requires the published Microsoft
Teams schema); it asserts the essentials that make the agent dual-surface on
Microsoft Teams AND Microsoft 365 Copilot: manifest v1.21, a personal-scope
bot, and a ``customEngineAgents`` entry of ``{id, type: "bot"}``.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

MANIFEST = Path(__file__).resolve().parent.parent / "appPackage" / "manifest.json"


def main() -> int:
    manifest = json.loads(MANIFEST.read_text())
    errors: list[str] = []

    if manifest.get("manifestVersion") != "1.21":
        errors.append(
            "manifestVersion must be '1.21' (custom-engine agents); got "
            f"{manifest.get('manifestVersion')!r}"
        )

    for key in ("id", "name", "developer", "bots", "copilotAgents"):
        if key not in manifest:
            errors.append(f"missing required top-level key: {key!r}")

    bots = manifest.get("bots") or []
    if not any("personal" in (b.get("scopes") or []) for b in bots):
        errors.append("a personal-scope bot is required for 1:1 chat")

    ceas = (manifest.get("copilotAgents") or {}).get("customEngineAgents") or []
    if not ceas:
        errors.append("copilotAgents.customEngineAgents is required for M365 Copilot")
    for i, item in enumerate(ceas):
        if item.get("type") != "bot":
            errors.append(f"customEngineAgents[{i}].type must be 'bot'")
        if not item.get("id"):
            errors.append(f"customEngineAgents[{i}].id is required")
        extra = set(item) - {"id", "type"}
        if extra:
            errors.append(
                f"customEngineAgents[{i}] has unexpected keys {sorted(extra)} "
                "(v1.21 allows only id + type)"
            )

    if errors:
        print("MANIFEST INVALID:")
        for err in errors:
            print(f"  - {err}")
        return 1

    print(f"manifest OK — Teams v1.21 dual-surface ({MANIFEST.name})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
