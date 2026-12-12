"""Turn ingested tables into eligibility, clusters, stability and evidence.

Implements PRD v0.2 section 6: cast positions only (no landing estimate), phases kept
apart, n counted over eligible team-rounds, k over distinct rounds in a cluster.
"""
from __future__ import annotations

import collections
import json
import math
import pathlib
from typing import Any

import pyarrow.parquet as pq

from . import config

CLUSTER_SCHEMA_FIELDS = [
    "cluster_key", "team_id", "team_name", "map", "side", "agent", "ability", "rank",
    "centre_x", "centre_y", "centre_u", "centre_v", "samples", "rounds_action", "n_action",
    "k_0_20", "k_20_40", "k_40p", "k_prep", "series_count", "series_keys", "stable", "shift_cm",
    "top3_stable",
]


def _dist(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def dbscan(points: list[tuple[float, float, str, str]], radius: float,
           min_rounds: int) -> list[dict[str, Any]]:
    """Union-find DBSCAN over cast points.

    points: (x, y, round_id, series_id). A cluster needs ``min_rounds`` distinct rounds.
    """
    n = len(points)
    if n == 0:
        return []
    cell = radius
    buckets: dict[tuple[int, int], list[int]] = collections.defaultdict(list)
    for idx, p in enumerate(points):
        buckets[(int(p[0] // cell), int(p[1] // cell))].append(idx)
    parent = list(range(n))

    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for idx, p in enumerate(points):
        cx, cy = int(p[0] // cell), int(p[1] // cell)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for other in buckets.get((cx + dx, cy + dy), ()):
                    if other <= idx:
                        continue
                    q = points[other]
                    if _dist(p, q) <= radius:
                        union(idx, other)
    groups: dict[int, list[tuple[float, float, str, str]]] = collections.defaultdict(list)
    for idx, p in enumerate(points):
        groups[find(idx)].append(p)
    out: list[dict[str, Any]] = []
    for pts in groups.values():
        rounds = {p[2] for p in pts}
        if len(rounds) < min_rounds:
            continue
        out.append({
            "x": sum(p[0] for p in pts) / len(pts),
            "y": sum(p[1] for p in pts) / len(pts),
            "rounds": rounds,
            "series": {p[3] for p in pts},
            "samples": len(pts),
            "points": pts,
        })
    out.sort(key=lambda cluster: (-len(cluster["rounds"]), -int(cluster["samples"])))
    return out


def _phase_clock(cast: dict[str, Any]) -> float | None:
    value = cast.get("clock_s")
    return None if value is None else float(value)


def _k_by_phase(points: list[tuple[float, float, str, str, str, float | None]]) -> dict[str, int]:
    seen: dict[str, set[str]] = {p: set() for p in config.PHASES}
    for _x, _y, round_id, _series, phase, _clock in points:
        seen.setdefault(phase, set()).add(round_id)
    return {
        "action_all": len(seen.get("action_all") or set()),
        "0-20": len(seen.get("0-20") or set()),
        "20-40": len(seen.get("20-40") or set()),
        "40+": len(seen.get("40+") or set()),
        "prep": len(seen.get("prep") or set()),
    }


def run(parquet_dir: pathlib.Path, out: pathlib.Path) -> dict[str, Any]:
    out.mkdir(parents=True, exist_ok=True)
    games = pq.read_table(parquet_dir / "games.parquet").to_pylist()
    rounds = pq.read_table(parquet_dir / "rounds.parquet").to_pylist()
    players = pq.read_table(parquet_dir / "round_players.parquet").to_pylist()
    casts = pq.read_table(parquet_dir / "casts.parquet").to_pylist()

    game_by_id = {g["game_id"]: g for g in games}
    valid_games = {g["game_id"] for g in games if g["session_valid"]}

    # ---- round geometry: duration and sides per team ----------------------
    round_info: dict[str, dict[str, Any]] = {}
    for r in rounds:
        g = game_by_id.get(r["game_id"])
        if not g or r["game_id"] not in valid_games:
            continue
        try:
            import datetime as dt
            start = dt.datetime.fromisoformat(r["action_ts"].replace("Z", "+00:00")).timestamp()
            end = dt.datetime.fromisoformat(r["end_ts"].replace("Z", "+00:00")).timestamp()
            freeze = dt.datetime.fromisoformat(r["freeze_ts"].replace("Z", "+00:00")).timestamp() if r["freeze_ts"] else None
        except Exception:
            continue
        duration = max(0.0, end - start)
        round_info[r["round_id"]] = {
            "round_id": r["round_id"], "series_id": r["series_id"], "game_id": r["game_id"],
            "map": g["map"], "duration": duration, "freeze": freeze, "start": start,
            "teams": {g["team1_id"]: (g["team1_name"], r["team1_side"]),
                      g["team2_id"]: (g["team2_name"], r["team2_side"])},
        }

    # ---- eligibility: one row per (team, round, agent) with phase flags ---
    eligibility_rows: list[dict[str, Any]] = []
    for p in players:
        info = round_info.get(p["round_id"])
        if not info or not p["side"]:
            continue
        duration = info["duration"]
        phases = {"action_all": True, "0-20": duration >= 20, "20-40": duration >= 40,
                  "40+": duration > 40, "prep": info["freeze"] is not None}
        eligibility_rows.append({
            "round_id": p["round_id"], "series_id": p["series_id"], "game_id": p["game_id"],
            "team_id": p["team_id"], "team_name": p["team_name"], "map": info["map"],
            "side": p["side"], "agent": p["agent"], **{f"elig_{k}": v for k, v in phases.items()},
        })

    # n per (team, map, side, agent, phase)
    n_counter: dict[tuple[str, str, str, str, str], int] = collections.Counter()
    for row in eligibility_rows:
        for phase in config.PHASES:
            if row.get(f"elig_{phase}"):
                n_counter[(row["team_id"], row["map"], row["side"], row["agent"], phase)] += 1

    # ---- casts grouped for clustering (action phases only) ----------------
    groups: dict[tuple[str, str, str, str, str, str], list[dict[str, Any]]] = collections.defaultdict(list)
    for c in casts:
        if c["quality"] != "ok":
            continue
        if c["phase"] != "prep" and not c["in_grid"]:
            continue
        if c["x"] is None or c["y"] is None or not c["ability"]:
            continue
        family = "prep" if c["phase"] == "prep" else "action"
        key = (c["team_id"], c["team_name"], round_info.get(c["round_id"], {}).get("map") or "",
               (round_info.get(c["round_id"], {}).get("teams", {}).get(c["team_id"], (None, None))[1] or ""),
               c["agent"], c["ability"], family)
        if not key[2] or not key[3]:
            continue
        groups[key].append(c)

    map_bounds = _map_bounds(games)

    cluster_rows: list[dict[str, Any]] = []
    evidence_rows: list[dict[str, Any]] = []
    for (team_id, team_name, map_name, side, agent, ability, family), rows in groups.items():
        if agent is None or ability is None:
            continue
        points = [(r["x"], r["y"], r["round_id"], r["series_id"], r["phase"], _phase_clock(r))
                  for r in rows]
        # Pass the full rows so a cluster keeps its own casts; single-linkage clusters can be
        # wider than the radius, and re-filtering by the centroid would undercount k.
        clusters = dbscan(points, config.DBSCAN_RADIUS_CM, config.MIN_CLUSTER_ROUNDS)
        if not clusters:
            continue
        loso = _loso(points, clusters)
        bounds = map_bounds.get(map_name)
        for rank, cl in enumerate(clusters[:3], start=1):
            pts = cl["points"]
            k = _k_by_phase(pts)
            n_family = n_counter[(team_id, map_name, side, agent,
                                 "prep" if family == "prep" else "action_all")]
            cu, cv = _normalise(cl["x"], cl["y"], bounds)
            stable, shift, top3 = loso.get(id(cl), (False, None, False))
            key = f"{team_id}|{map_name}|{side}|{agent}|{ability}|{rank}|{family}"
            cluster_rows.append({
                "cluster_key": key, "team_id": team_id, "team_name": team_name,
                "map": map_name, "side": side, "agent": agent, "ability": ability, "rank": rank,
                "centre_x": cl["x"], "centre_y": cl["y"], "centre_u": cu, "centre_v": cv,
                "family": family, "samples": cl["samples"], "rounds_action": len(cl["rounds"]),
                "n_action": n_family,
                "k_0_20": k["0-20"] if family == "action" else 0,
                "k_20_40": k["20-40"] if family == "action" else 0,
                "k_40p": k["40+"] if family == "action" else 0,
                "k_prep": k["prep"] if family == "prep" else 0,
                "series_count": len(cl["series"]),
                "series_keys": sorted(cl["series"]), "stable": stable,
                "shift_cm": shift, "top3_stable": top3,
            })
            for p in pts:
                evidence_rows.append({
                    "cluster_key": key, "round_id": p[2], "series_id": p[3], "phase": p[4],
                    "clock_s": p[5], "x": p[0], "y": p[1],
                })

    _write_parquet(out / "eligibility.parquet", eligibility_rows)
    _write_parquet(out / "clusters.parquet", cluster_rows)
    _write_parquet(out / "evidence.parquet", evidence_rows)

    summary = {
        "rounds": len(round_info),
        "eligibility_rows": len(eligibility_rows),
        "cast_rows": len(casts),
        "cast_groups": len(groups),
        "clusters": len(cluster_rows),
        "clusters_stable": sum(1 for c in cluster_rows if c["stable"]),
        "method_version": config.METHOD_VERSION,
    }
    (out / "derive-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1),
                                             encoding="utf-8")
    return summary


def _loso(points: list[tuple[float, float, str, str, str, float | None]],
          clusters: list[dict[str, Any]]) -> dict[int, tuple[bool, int | None, bool]]:
    """Leave-one-series-out check for each cluster (PRD 6.3)."""
    result: dict[int, tuple[bool, int | None, bool]] = {}
    for cl in clusters:
        base = (cl["x"], cl["y"])
        worst = 0.0
        ok = True
        top3 = True
        for drop in sorted(cl["series"]):
            subset = [(p[0], p[1], p[2], p[3]) for p in points if p[3] != drop]
            again = dbscan(subset, config.DBSCAN_RADIUS_CM, config.MIN_CLUSTER_ROUNDS)
            if not again:
                ok = False
                break
            match = min(again, key=lambda cluster: _dist((cluster["x"], cluster["y"]), base))
            shift = _dist((match["x"], match["y"]), base)
            worst = max(worst, shift)
            if len(match["rounds"]) < config.MIN_CLUSTER_ROUNDS or shift > config.LOSO_MAX_CENTRE_SHIFT_CM:
                ok = False
                break
            if match not in again[: config.LOSO_TOP_N]:
                top3 = False
        result[id(cl)] = (ok, int(worst) if worst else 0, top3)
    return result


def _map_bounds(games: list[dict[str, Any]]) -> dict[str, tuple[float, float, float, float]]:
    """Median bounds across games of the same map (bounds are repeated per game)."""
    per_map: dict[str, list[tuple[float, float, float, float]]] = collections.defaultdict(list)
    for g in games:
        vals = (g["bounds_min_x"], g["bounds_min_y"], g["bounds_max_x"], g["bounds_max_y"])
        if None not in vals:
            per_map[g["map"]].append(vals)  # type: ignore[arg-type]
    out = {}
    for map_name, rows in per_map.items():
        rows.sort()
        out[map_name] = rows[len(rows) // 2]
    return out


def _normalise(x: float, y: float, bounds: tuple[float, float, float, float] | None) -> tuple[float | None, float | None]:
    if not bounds:
        return None, None
    minx, miny, maxx, maxy = bounds
    if maxx == minx or maxy == miny:
        return None, None
    return round((x - minx) / (maxx - minx), 4), round((y - miny) / (maxy - miny), 4)


def _write_parquet(path: pathlib.Path, rows: list[dict[str, Any]]) -> None:
    import pyarrow as pa
    if not rows:
        pa.Table.from_pylist([], schema=pa.schema([])).to_pandas() if False else None
        path.write_bytes(b"")
        return
    table = pa.Table.from_pylist(rows)
    import pyarrow.parquet as parquet
    parquet.write_table(table, path, compression="zstd")
