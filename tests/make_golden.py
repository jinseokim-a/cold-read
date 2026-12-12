"""Independent counter used to fill the local golden fixtures.

Reads the raw series files (not the pipeline tables) and counts what tests/golden expects.
Run: python3 tests/make_golden.py
"""
from __future__ import annotations

import json
import pathlib
import zstandard

DATA = pathlib.Path("/workspace/hackathons/cloud9-valorant/data")
TARGETS = {"2748750": "Cloud9 vs G2 Esports (VCT Americas Kickoff 2025)",
           "2819676": "Cloud9 vs FURIA (VCT Americas Stage 2 2025)",
           "2972877": "Cloud9 GC vs ROSO GC (Game Changers NA 2026)"}


def read(path):
    with zstandard.open(str(path), "rt", encoding="utf-8") as handle:
        for line in handle:
            yield json.loads(line)


def count(series_id: str) -> dict:
    feed = DATA / "val" / f"events_{series_id}_grid.jsonl.zst"
    sup = DATA / "val-ability-supplements" / f"{series_id}.jsonl.zst"
    games: dict[str, str] = {}
    rounds = set()
    rolled = set()
    current = None
    first_sides = None
    for env in read(feed):
        for event in env["events"]:
            etype = event["type"]
            if etype == "series-started-game":
                for g in ((event.get("actor") or {}).get("state") or {}).get("games") or []:
                    if g.get("id"):
                        current = g["id"]
                        games[g["id"]] = (g.get("map") or {}).get("name")
            elif etype == "series-!started-game":
                for g in ((event.get("actor") or {}).get("state") or {}).get("games") or []:
                    if g.get("id"):
                        rolled.add(g["id"])
            elif etype == "round-ended-freezetime" and current:
                state = (event.get("actor") or {}).get("state") or {}
                rid = state.get("id")
                if isinstance(rid, str) and rid.startswith("round-"):
                    rounds.add((current, int(rid.split("-")[1])))
                    if first_sides is None:
                        first_sides = sorted(t.get("side") for t in state.get("teams") or [])
    casts = sum(1 for _ in read(sup)) if sup.exists() else 0
    return {
        "series_id": series_id,
        "label": TARGETS[series_id],
        "games": len([g for g in games if g not in rolled]),
        "rounds": len([r for r in rounds if r[0] not in rolled]),
        "casts_total": casts,
        "first_round_sides": first_sides,
        "note": "counted by tests/make_golden.py from the raw feed, independent of the pipeline",
    }


def main() -> None:
    out = pathlib.Path(__file__).resolve().parent / "golden"
    out.mkdir(parents=True, exist_ok=True)
    for series_id in TARGETS:
        spec = count(series_id)
        (out / f"{series_id}.json").write_text(json.dumps(spec, ensure_ascii=False, indent=1),
                                              encoding="utf-8")
        print(spec)


if __name__ == "__main__":
    main()
