"""Build the public, licence-safe aggregate files the static app reads.

Only aggregate counts, normalised cluster centres, stability flags and denominators are
published. Round identifiers, per-round coordinates and source series identifiers never
leave this step (PRD 7.3, 10).
"""
from __future__ import annotations

import collections
import datetime as dt
import json
import pathlib
import re
from typing import Any

import pyarrow.parquet as pq

from . import config

PUBLIC_KEYS = {
    "cluster": {"map", "side", "agent", "ability", "rank", "u", "v", "samples", "k",
                "series", "stable", "shift", "gates"},
    "team": {"slug", "name", "team_id"},
    "denominator": {"map", "side", "agent", "n"},
    "index": {"method_version", "data_version", "generated_at", "teams", "maps", "abilities",
              "demo", "notices", "totals"},
}


def slugify(name: str, team_id: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "team"
    return f"{base}-{team_id}"


def _read(path: pathlib.Path) -> list[dict[str, Any]]:
    if not path.exists() or path.stat().st_size == 0:
        return []
    return pq.read_table(path).to_pylist()


def run(parquet_dir: pathlib.Path, derived_dir: pathlib.Path, out: pathlib.Path,
        demo_manifest: pathlib.Path) -> dict[str, Any]:
    out.mkdir(parents=True, exist_ok=True)
    games = _read(parquet_dir / "games.parquet")
    clusters = _read(derived_dir / "clusters.parquet")
    eligibility = _read(derived_dir / "eligibility.parquet")
    casts = _read(parquet_dir / "casts.parquet")
    ingest_summary = json.loads((parquet_dir.parent / "ingest-summary.json").read_text(encoding="utf-8")) \
        if (parquet_dir.parent / "ingest-summary.json").exists() else {}
    demo = json.loads(demo_manifest.read_text(encoding="utf-8"))

    team_names = {}
    for g in games:
        team_names[g["team1_id"]] = g["team1_name"]
        team_names[g["team2_id"]] = g["team2_name"]
    slugs = {tid: slugify(name, tid) for tid, name in team_names.items()}

    # denominators: n per (team, map, side, agent, phase)
    n_by: dict[tuple[str, str, str, str], dict[str, int]] = collections.defaultdict(
        lambda: {p: 0 for p in config.PHASES})
    for row in eligibility:
        for phase in config.PHASES:
            if row.get(f"elig_{phase}"):
                n_by[(row["team_id"], row["map"], row["side"], row["agent"])][phase] += 1

    demo_team_ids = set(demo.get("team_ids") or [])
    published_teams = sorted(tid for tid in team_names if not demo_team_ids or tid in demo_team_ids)

    by_team: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for c in clusters:
        if c["team_id"] not in published_teams:
            continue
        by_team[c["team_id"]].append(c)

    totals = {"clusters": 0, "clusters_stable": 0,
              "rounds": len(_read(derived_dir.parent / "parquet" / "rounds.parquet"))}
    for team_id in published_teams:
        rows = sorted(by_team.get(team_id, []),
                      key=lambda item: (item["map"] or "", item["side"] or "", item["agent"] or "",
                                        item["ability"] or "", item["rank"]))
        denoms = []
        for (tid, map_name, side, agent), phases in sorted(n_by.items()):
            if tid != team_id:
                continue
            if phases["action_all"] == 0:
                continue
            denoms.append({"map": map_name, "side": side, "agent": agent, "n": phases})
        cluster_out = []
        for c in rows:
            n = n_by.get((c["team_id"], c["map"], c["side"], c["agent"]),
                         {p: 0 for p in config.PHASES})
            gates = _gates(c, n, c.get("family", "action"))
            cluster_out.append({
                "family": c.get("family", "action"),
                "map": c["map"], "side": c["side"], "agent": c["agent"], "ability": c["ability"],
                "rank": c["rank"], "u": c["centre_u"], "v": c["centre_v"],
                "samples": c["samples"],
                "k": {"action_all": c["rounds_action"] if c.get("family", "action") == "action" else 0,
                      "0-20": c["k_0_20"], "20-40": c["k_20_40"], "40+": c["k_40p"],
                      "prep": c["k_prep"] if c.get("family") == "prep" else 0},
                "series": c["series_count"], "stable": bool(c["stable"]),
                "shift": c["shift_cm"], "gates": gates,
            })
        payload = {
            "team": {"slug": slugs[team_id], "name": team_names[team_id], "team_id": team_id},
            "denominators": denoms,
            "clusters": cluster_out,
            "totals": {"clusters": len(cluster_out),
                       "stable": sum(1 for c in cluster_out if c["stable"])},
        }
        (out / f"team-{slugs[team_id]}.json").write_text(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        totals["clusters"] += len(cluster_out)
        totals["clusters_stable"] += payload["totals"]["stable"]

    # map silhouette from cast density (aggregate only)
    map_by_round = {r["round_id"]: next((g["map"] for g in games if g["game_id"] == r["game_id"]), None)
                    for r in _read(parquet_dir / "rounds.parquet")}
    silhouettes = _silhouettes(games, casts, map_by_round)
    (out / "silhouettes.json").write_text(
        json.dumps(silhouettes, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    maps = sorted({g["map"] for g in games})
    abilities = sorted({c["ability"] for t in published_teams for c in by_team.get(t, [])})
    index = {
        "method_version": config.METHOD_VERSION,
        "data_version": config.DATA_SCHEMA_VERSION,
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "teams": [{"slug": slugs[t], "name": team_names[t], "team_id": t,
                   "file": f"team-{slugs[t]}.json"} for t in published_teams],
        "maps": maps,
        "abilities": abilities,
        "demo": demo,
        "notices": {
            "position_rate": _rate_notice(games, demo_team_ids),
            "phase_rule": "prep is reported separately and is not part of action_all",
            "cast_only": "zones are cast positions, not device or landing positions",
            "ingest": ingest_summary.get("stats", {}),
        },
        "totals": totals,
    }
    (out / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    check_public_keys(out)
    return {"teams": len(published_teams), **totals}


def cluster_out_rows(by_team: dict[str, list[dict[str, Any]]], teams: list[str]) -> list[dict[str, Any]]:
    return [c for t in teams for c in by_team.get(t, [])]


def _gates(cluster: dict[str, Any], n: dict[str, int], family: str = "action") -> dict[str, Any]:
    n_action = n.get("prep", 0) if family == "prep" else n.get("action_all", 0)
    k = cluster["rounds_action"]
    return {
        "n_ok": n_action >= config.N_MIN,
        "k_ok": k >= config.K_MIN,
        "series_ok": cluster["series_count"] >= config.SERIES_MIN,
        "stable_ok": bool(cluster["stable"]),
        "pinnable": bool(n_action >= config.N_MIN and k >= config.K_MIN
                         and cluster["series_count"] >= config.SERIES_MIN and cluster["stable"]),
        "n": n_action,
        "k": k,
        "series": cluster["series_count"],
    }


def _rate_notice(games: list[dict[str, Any]], demo_team_ids: set[str]) -> dict[str, Any]:
    """Report the movement-sample rate we know about: VCT Americas 2025 is 1 Hz."""
    counts = collections.Counter()
    for g in games:
        if not demo_team_ids or g["team1_id"] in demo_team_ids or g["team2_id"] in demo_team_ids:
            counts[g["patch"]] += 1
    return {"note": "VCT Americas 2025 series carry 1 Hz movement samples; 2026 series 5 Hz",
            "games_by_patch": dict(sorted(counts.items()))}


def _silhouettes(games: list[dict[str, Any]], casts: list[dict[str, Any]],
                 map_by_round: dict[str, str | None]) -> dict[str, Any]:
    bounds = collections.defaultdict(list)
    for g in games:
        if None not in (g["bounds_min_x"], g["bounds_min_y"], g["bounds_max_x"], g["bounds_max_y"]):
            bounds[g["map"]].append((g["bounds_min_x"], g["bounds_min_y"],
                                     g["bounds_max_x"], g["bounds_max_y"]))
    median = {}
    for name, rows in bounds.items():
        rows.sort()
        median[name] = rows[len(rows) // 2]
    grid = 48
    cells: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    for c in casts:
        b = median.get(map_by_round.get(c["round_id"]) or "")
        if not b or c["x"] is None or c["y"] is None:
            continue
        u = (c["x"] - b[0]) / (b[2] - b[0]) if b[2] != b[0] else None
        v = (c["y"] - b[1]) / (b[3] - b[1]) if b[3] != b[1] else None
        if u is None or v is None or not (0 <= u <= 1 and 0 <= v <= 1):
            continue
        cells[map_by_round.get(c["round_id"]) or ""][(min(grid - 1, int(u * grid)), min(grid - 1, int(v * grid)))] += 1
    out = {}
    for name, counter in cells.items():
        out[name] = {"grid": grid,
                     "cells": [[cx, cy, count] for (cx, cy), count in sorted(counter.items())]}
    return out


def check_public_keys(out: pathlib.Path) -> None:
    """Fail loudly if a public file carries identifiers we promised not to publish."""
    forbidden = {"round_id", "game_id", "series_id", "cast_id", "player_id", "x", "y", "t"}
    for path in out.glob("*.json"):
        text = path.read_text(encoding="utf-8")
        for key in forbidden:
            if f'"{key}"' in text:
                raise SystemExit(f"public file {path.name} contains forbidden key {key}")
