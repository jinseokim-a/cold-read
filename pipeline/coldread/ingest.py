"""Stream the GRID starter repository into normalised parquet tables.

Only the files named in the corpus list are read. Nothing derived from the data is
written outside ``build/`` (local, ignored).
"""
from __future__ import annotations

import collections
import csv
import gzip
import json
import pathlib
import datetime as dt
from typing import Any, Iterable

import pyarrow as pa
import pyarrow.parquet as pq
import zstandard

from . import config

GAME_SCHEMA = pa.schema([
    ("series_id", pa.string()), ("game_id", pa.string()), ("game_number", pa.int32()),
    ("map", pa.string()), ("patch", pa.string()), ("session", pa.int32()),
    ("session_valid", pa.bool_()), ("team1_id", pa.string()), ("team1_name", pa.string()),
    ("team2_id", pa.string()), ("team2_name", pa.string()), ("started_at", pa.string()),
    ("bounds_min_x", pa.float64()), ("bounds_min_y", pa.float64()),
    ("bounds_max_x", pa.float64()), ("bounds_max_y", pa.float64()),
])

ROUND_SCHEMA = pa.schema([
    ("series_id", pa.string()), ("game_id", pa.string()), ("round_id", pa.string()),
    ("seq", pa.int32()), ("freeze_ts", pa.string()), ("action_ts", pa.string()),
    ("end_ts", pa.string()), ("team1_side", pa.string()), ("team2_side", pa.string()),
    ("winner_team_id", pa.string()),
])

PLAYER_ROUND_SCHEMA = pa.schema([
    ("round_id", pa.string()), ("series_id", pa.string()), ("game_id", pa.string()),
    ("team_id", pa.string()), ("team_name", pa.string()), ("player_id", pa.string()),
    ("player_name", pa.string()), ("agent", pa.string()), ("side", pa.string()),
])

CAST_SCHEMA = pa.schema([
    ("cast_id", pa.string()), ("round_id", pa.string()), ("series_id", pa.string()),
    ("game_id", pa.string()), ("team_id", pa.string()), ("team_name", pa.string()),
    ("player_id", pa.string()), ("agent", pa.string()), ("ability", pa.string()),
    ("slot", pa.string()), ("phase", pa.string()), ("clock_s", pa.float64()),
    ("t", pa.string()), ("x", pa.float64()), ("y", pa.float64()), ("z", pa.float64()),
    ("quality", pa.string()), ("in_grid", pa.bool_()),
])

SKIP_FIELDS = ("series_id", "reason", "detail")


def parse_ts(value: str) -> dt.datetime:
    return dt.datetime.fromisoformat(value.replace("Z", "+00:00"))


def read_jsonl_zst(path: pathlib.Path) -> Iterable[dict[str, Any]]:
    with zstandard.open(str(path), "rt", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def load_meta(data_dir: pathlib.Path) -> dict[str, Any]:
    meta_dir = data_dir / "meta"

    def rows(name: str) -> list[dict[str, str]]:
        with open(meta_dir / f"{name}.csv", encoding="utf-8") as handle:
            return [r for r in csv.DictReader(handle) if r["title"] == "val"]

    return {
        "games": {r["game_id"]: r for r in rows("games")},
        "teams": {r["team_id"]: r for r in rows("teams")},
        "players": {r["player_id"]: r for r in rows("players")},
        "rosters": rows("rosters"),
    }


def scan_feed(path: pathlib.Path) -> dict[str, Any]:
    """One pass over a series feed. Returns game/round/rollback facts."""
    games: dict[str, dict[str, Any]] = {}
    rounds: dict[tuple[str, int], dict[str, Any]] = {}
    rolled_back: set[str] = set()
    winners: dict[tuple[str, int], str] = {}
    last_ts: dict[str, str] = {}
    current: str | None = None
    sessions = 0

    for env in read_jsonl_zst(path):
        ts = env["occurredAt"]
        for event in env["events"]:
            etype = event["type"]
            if etype == "grid-started-feed":
                sessions += 1
            if etype == "series-started-game":
                state = (event.get("actor") or {}).get("state") or {}
                for game in state.get("games") or []:
                    gid = game.get("id")
                    if not gid:
                        continue
                    current = gid
                    map_info = game.get("map") or {}
                    games[gid] = {
                        "game_id": gid,
                        "map": map_info.get("name"),
                        "bounds": map_info.get("bounds"),
                        "teams": {t["id"]: t.get("name") for t in game.get("teams") or []},
                        "started_at": game.get("startedAt") or ts,
                        "sequence": game.get("sequenceNumber"),
                    }
                continue
            if etype == "series-!started-game":
                state = (event.get("actor") or {}).get("state") or {}
                for game in state.get("games") or []:
                    if game.get("id"):
                        rolled_back.add(game["id"])
                continue
            if current is None:
                continue
            if etype in ("round-started-freezetime", "round-ended-freezetime"):
                state = (event.get("actor") or {}).get("state") or {}
                rid = state.get("id")
                if not (isinstance(rid, str) and rid.startswith("round-")):
                    continue
                seq = int(rid.split("-")[1])
                rec = rounds.setdefault((current, seq), {})
                rec.setdefault("sides", {t["id"]: t.get("side") for t in state.get("teams") or []})
                if etype == "round-started-freezetime":
                    rec.setdefault("freeze_ts", ts)
                else:
                    rec["action_ts"] = ts
            elif etype == "team-won-round":
                state = (event.get("actor") or {}).get("state") or {}
                rid = state.get("id")
                target = (event.get("target") or {}).get("state") or {}
                if isinstance(rid, str) and rid.startswith("round-") and target.get("id"):
                    winners[(current, int(rid.split("-")[1]))] = target["id"]
            else:
                state = (event.get("actor") or {}).get("state") or {}
                rid = state.get("id")
                if isinstance(rid, str) and rid.startswith("round-"):
                    seq = int(rid.split("-")[1])
                    rounds.setdefault((current, seq), {}).setdefault("sides", {})
        last_ts[current or ""] = ts

    return {
        "games": games, "rounds": rounds, "rolled_back": rolled_back,
        "winners": winners, "last_ts": last_ts, "sessions": max(sessions, 1),
    }


def series_files(data_dir: pathlib.Path, series_id: str) -> tuple[pathlib.Path, pathlib.Path]:
    return (data_dir / "val" / f"events_{series_id}_grid.jsonl.zst",
            data_dir / "val-ability-supplements" / f"{series_id}.jsonl.zst")


def run(data_dir: pathlib.Path, corpus: pathlib.Path, out: pathlib.Path) -> dict[str, Any]:
    out.mkdir(parents=True, exist_ok=True)
    (out / "parquet").mkdir(exist_ok=True)
    meta = load_meta(data_dir)
    roster = {(r["series_id"], r["game_id"], r["player_id"]): r for r in meta["rosters"]}
    corpus_ids = json.loads(corpus.read_text(encoding="utf-8"))["series_ids"]

    game_rows, round_rows, player_rows, cast_rows = [], [], [], []
    skipped: list[dict[str, str]] = []
    reject: collections.Counter = collections.Counter()
    stats = {"series": 0, "games": 0, "rounds": 0, "casts": 0, "unlinked": 0}

    for series_id in corpus_ids:
        feed, supplement = series_files(data_dir, series_id)
        if not feed.exists():
            skipped.append({"series_id": series_id, "reason": "missing_feed", "detail": str(feed)})
            continue
        try:
            facts = scan_feed(feed)
        except Exception as exc:  # corrupt archive or broken line
            skipped.append({"series_id": series_id, "reason": "corrupt", "detail": str(exc)[:200]})
            continue
        stats["series"] += 1

        for gid, info in facts["games"].items():
            if gid in facts["rolled_back"] or gid not in meta["games"]:
                skipped.append({"series_id": series_id, "reason": "rolled_back_or_unknown_game", "detail": gid})
                continue
            mrow = meta["games"][gid]
            bounds = info.get("bounds") or {}
            bmin = (bounds or {}).get("min") or {}
            bmax = (bounds or {}).get("max") or {}
            game_rows.append({
                "series_id": series_id, "game_id": gid,
                "game_number": int(mrow["game_number"] or 0), "map": mrow["map"],
                "patch": mrow["patch"], "session": int(mrow["session"] or 1),
                "session_valid": mrow["session_valid"] == "True",
                "team1_id": mrow["team1_id"], "team1_name": mrow["team1_name"],
                "team2_id": mrow["team2_id"], "team2_name": mrow["team2_name"],
                "started_at": mrow["started_at"],
                "bounds_min_x": bmin.get("x"), "bounds_min_y": bmin.get("y"),
                "bounds_max_x": bmax.get("x"), "bounds_max_y": bmax.get("y"),
            })
            stats["games"] += 1

            seqs = sorted(s for (g, s) in facts["rounds"] if g == gid)
            for pos, seq in enumerate(seqs):
                rec = facts["rounds"][(gid, seq)]
                action = rec.get("action_ts")
                if not action:
                    continue
                nxt = facts["rounds"].get((gid, seqs[pos + 1]), {}).get("freeze_ts") if pos + 1 < len(seqs) else None
                end = nxt or facts["last_ts"].get(gid) or action
                sides = rec.get("sides") or {}
                round_rows.append({
                    "series_id": series_id, "game_id": gid, "round_id": f"{gid}:{seq}",
                    "seq": seq, "freeze_ts": rec.get("freeze_ts"), "action_ts": action,
                    "end_ts": end,
                    "team1_side": sides.get(mrow["team1_id"]), "team2_side": sides.get(mrow["team2_id"]),
                    "winner_team_id": facts["winners"].get((gid, seq)),
                })
                stats["rounds"] += 1
                for team_id, team_name in ((mrow["team1_id"], mrow["team1_name"]),
                                           (mrow["team2_id"], mrow["team2_name"])):
                    side = sides.get(team_id)
                    for (s_id, g_id, p_id), r in roster.items():
                        if s_id != series_id or g_id != gid:
                            continue
                        if r["team_id"] != team_id:
                            continue
                        player_rows.append({
                            "round_id": f"{gid}:{seq}", "series_id": series_id, "game_id": gid,
                            "team_id": team_id, "team_name": team_name, "player_id": p_id,
                            "player_name": r["player_name"], "agent": r["character_name"],
                            "side": side,
                        })

        if not supplement.exists():
            skipped.append({"series_id": series_id, "reason": "no_supplement", "detail": ""})
            continue

        # (freeze, action, round_id, freeze_is_sane). A freeze timestamp is only trusted when it
        # sits inside a plausible buy window before its own action start; restarted maps can leave
        # a freeze event from an earlier attempt far before the action phase.
        window: dict[str, list[tuple[float, float, str, bool]]] = {}
        for row in round_rows:
            if row["series_id"] != series_id:
                continue
            action = parse_ts(row["action_ts"]).timestamp()
            freeze = parse_ts(row["freeze_ts"]).timestamp() if row["freeze_ts"] else None
            sane = freeze is not None and 0 < action - freeze <= 90
            window.setdefault(row["game_id"], []).append((freeze if freeze is not None else action - 30,
                                                          action, row["round_id"], sane))
        for gid in window:
            window[gid].sort()

        for rec_index, rec in enumerate(read_jsonl_zst(supplement)):
            pos = (rec.get("interpolated") or {}).get("position")
            quality = rec.get("quality")
            t = rec.get("occurred_at")
            if not t:
                continue
            gid = rec.get("game_id")
            if gid not in window:
                stats["unlinked"] += 1
                reject["no_window"] += 1
                continue
            ts = parse_ts(t).timestamp()
            phase = None
            round_id = None
            rounds_for_game = window[gid]
            in_grid = bool(rec.get("in_grid"))
            for idx, (freeze, action, rid, sane) in enumerate(rounds_for_game):
                nxt = rounds_for_game[idx + 1] if idx + 1 < len(rounds_for_game) else None
                next_boundary = nxt[0] if (nxt and nxt[3]) else (nxt[1] if nxt else None)
                # A cast inside the buy window belongs to that round's prep phase, whether or not
                # GRID marks it in-round: sentinel setup happens before the barrier drops and the
                # product is about exactly that. The buy window is only trusted when its freeze
                # timestamp sits in a plausible range (see ``sane``).
                if sane and freeze <= ts < action:
                    phase, round_id = "prep", rid
                    break
                if action <= ts and (next_boundary is None or ts < next_boundary):
                    clock = ts - action
                    phase = "0-20" if clock < 20 else ("20-40" if clock < 40 else "40+")
                    round_id = rid
                    break
            if round_id is None:
                stats["unlinked"] += 1
                reject["no_round"] += 1
                continue
            if pos is None:
                stats["unlinked"] += 1
                reject["no_position"] += 1
                continue
            prow = roster.get((series_id, gid, rec.get("player_id")))
            if not prow:
                stats["unlinked"] += 1
                reject["no_roster"] += 1
                continue
            cast_rows.append({
                "cast_id": rec.get("grid_event_id") or f"{series_id}:{rec_index}:{rec.get('player_id')}",
                "round_id": round_id, "series_id": series_id, "game_id": gid,
                "team_id": prow["team_id"], "team_name": prow["team_name"],
                "player_id": rec.get("player_id"), "agent": prow["character_name"],
                "ability": rec.get("ability"), "slot": rec.get("slot"), "phase": phase,
                "clock_s": (parse_ts(t).timestamp() - next(
                    (a for _f, a, r, _sane in rounds_for_game if r == round_id), ts)),
                "t": t, "x": pos.get("x"), "y": pos.get("y"), "z": pos.get("z"),
                "quality": quality, "in_grid": bool(rec.get("in_grid")),
            })
            stats["casts"] += 1

    def write(name: str, schema: pa.Schema, rows: list[dict[str, Any]]) -> None:
        table = pa.Table.from_pylist(rows, schema=schema)
        pq.write_table(table, (out / "parquet" / f"{name}.parquet"), compression="zstd")

    write("games", GAME_SCHEMA, game_rows)
    write("rounds", ROUND_SCHEMA, round_rows)
    write("round_players", PLAYER_ROUND_SCHEMA, player_rows)
    write("casts", CAST_SCHEMA, cast_rows)
    (out / "skipped.json").write_text(json.dumps(skipped, ensure_ascii=False, indent=1), encoding="utf-8")

    summary = {"stats": stats, "reject": dict(reject), "skipped": len(skipped),
               "skipped_by_reason": _count(skipped, "reason"),
               "corpus": len(corpus_ids), "generated_at": dt.datetime.now(dt.timezone.utc).isoformat()}
    (out / "ingest-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1),
                                             encoding="utf-8")
    return summary


def _count(rows: list[dict[str, str]], key: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for row in rows:
        out[row[key]] = out.get(row[key], 0) + 1
    return out
