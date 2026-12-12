#!/usr/bin/env python3
"""Fail if a published aggregate file contains identifiers we promised not to publish."""
from __future__ import annotations

import json
import pathlib
import sys

PUBLIC = pathlib.Path("web/public/data")
FORBIDDEN_KEYS = {"round_id", "game_id", "series_id", "cast_id", "player_id", "x", "y", "t"}
ALLOWED_TOP = {
    "index.json": {"method_version", "data_version", "generated_at", "teams", "maps", "abilities",
                   "demo", "notices", "totals"},
    "silhouettes.json": None,
}


def walk(node: object, path: str, hits: list[str]) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            if key in FORBIDDEN_KEYS:
                hits.append(f"{path}.{key}")
            walk(value, f"{path}.{key}", hits)
    elif isinstance(node, list):
        for i, value in enumerate(node):
            walk(value, f"{path}[{i}]", hits)


def main() -> int:
    if not PUBLIC.exists():
        print("no public data directory yet — nothing to check")
        return 0
    problems: list[str] = []
    for path in sorted(PUBLIC.glob("*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            problems.append(f"{path.name}: invalid JSON ({exc})")
            continue
        hits: list[str] = []
        walk(payload, path.stem, hits)
        if hits:
            problems.append(f"{path.name}: forbidden keys {hits[:5]}")
    if problems:
        for p in problems:
            print(p)
        return 1
    print(f"ok: {len(list(PUBLIC.glob('*.json')))} public files, no identifiers")
    return 0


if __name__ == "__main__":
    sys.exit(main())
