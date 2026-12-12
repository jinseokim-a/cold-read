#!/usr/bin/env python3
"""Fail if a tracked file could redistribute the licensed match data."""
from __future__ import annotations

import subprocess
import sys

BANNED_SUFFIX = (".zst", ".jsonl", ".parquet", ".duckdb", ".sqlite")
BANNED_PREFIX = ("data/", "meta/", "build/", "stl-hackathon-2026-grid-starter/")
BANNED_NAME = ("series.csv",)


def main() -> int:
    tracked = subprocess.run(["git", "ls-files"], capture_output=True, text=True, check=True).stdout.split()
    bad = [f for f in tracked
           if f.endswith(BANNED_SUFFIX) or f.startswith(BANNED_PREFIX) or f.split("/")[-1] in BANNED_NAME]
    if bad:
        print("Refusing to commit licensed data:")
        for name in bad:
            print("  ", name)
        print("See DATA-LICENSE.md. Remove these paths from the index: git rm --cached <path>")
        return 1
    print(f"ok: {len(tracked)} tracked files, none licensed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
