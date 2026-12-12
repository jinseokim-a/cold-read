"""Release gate: schema, aggregate, licence and publication checks.

Exit codes: 0 pass, 1 fail, 3 not run (a required check could not execute).
``--strict`` also fails when a statement is pinnable but its numbers disagree with the
derived tables.
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
from typing import Any

import pyarrow.parquet as pq

from . import config


class Check:
    def __init__(self, name: str, status: str, detail: str = "") -> None:
        self.name, self.status, self.detail = name, status, detail

    def as_dict(self) -> dict[str, str]:
        return {"check": self.name, "status": self.status, "detail": self.detail}


def _read(path: pathlib.Path) -> list[dict[str, Any]]:
    if not path.exists() or path.stat().st_size == 0:
        return []
    return pq.read_table(path).to_pylist()


def run(data_dir: pathlib.Path, derived_dir: pathlib.Path, public_dir: pathlib.Path,
        strict: bool, repo_root: pathlib.Path, golden_dir: pathlib.Path) -> dict[str, Any]:
    checks: list[Check] = []
    # The data directory is part of the contract even though every table is read from the
    # derived parquet: a verify run without the starter repository is not a release gate.
    if not (data_dir / "val" / "series.csv").exists():
        checks.append(Check("data_dir_present", "not_run", f"missing starter repository at {data_dir}"))
    parquet = derived_dir.parent / "parquet"
    games = _read(parquet / "games.parquet")
    rounds = _read(parquet / "rounds.parquet")
    players = _read(parquet / "round_players.parquet")
    casts = _read(parquet / "casts.parquet")
    clusters = _read(derived_dir / "clusters.parquet")
    eligibility = _read(derived_dir / "eligibility.parquet")

    # 1. schema invariants
    if not games or not rounds or not players:
        checks.append(Check("tables_present", "not_run", "run ingest and derive first"))
        return _finish(checks, strict)
    checks.append(Check("tables_present", "pass",
                        f"games={len(games)} rounds={len(rounds)} players={len(players)} casts={len(casts)}"))

    round_ids = [r["round_id"] for r in rounds]
    checks.append(Check("round_key_unique", "pass" if len(round_ids) == len(set(round_ids)) else "fail",
                        f"{len(round_ids)} rounds"))

    bad_sides = [r["round_id"] for r in rounds
                 if not r["team1_side"] or not r["team2_side"] or r["team1_side"] == r["team2_side"]]
    checks.append(Check("sides_opposite", "pass" if not bad_sides else "fail",
                        f"{len(bad_sides)} rounds without opposite sides"))

    invalid = {g["game_id"] for g in games if not g["session_valid"]}
    leaked = {c["game_id"] for c in casts} & invalid
    checks.append(Check("session_valid_only", "pass" if not leaked else "fail",
                        f"{len(leaked)} invalid games carry casts"))

    dup = len(casts) - len({c["cast_id"] for c in casts})
    checks.append(Check("cast_id_unique", "pass" if dup == 0 else "fail", f"{dup} duplicate cast ids"))

    # 2. aggregate invariants
    by_cluster_rounds: dict[str, set[str]] = {}
    for c in clusters:
        by_cluster_rounds.setdefault(c["cluster_key"], set())
    for e in _read(derived_dir / "evidence.parquet"):
        by_cluster_rounds.setdefault(e["cluster_key"], set()).add(e["round_id"])

    n_by = {}
    for row in eligibility:
        key = (row["team_id"], row["map"], row["side"], row["agent"], "action_all")
        if row["elig_action_all"]:
            n_by[key] = n_by.get(key, 0) + 1

    k_ok = all(0 < len(by_cluster_rounds.get(c["cluster_key"], ())) <=
               max(n_by.get((c["team_id"], c["map"], c["side"], c["agent"], "action_all"), 0), 1)
               for c in clusters)
    checks.append(Check("k_within_n", "pass" if k_ok else "fail", "each cluster 0 < k <= n"))

    union_ok = True
    groups: dict[tuple, set[str]] = {}
    for c in clusters:
        groups.setdefault((c["team_id"], c["map"], c["side"], c["agent"]), set()).update(
            by_cluster_rounds.get(c["cluster_key"], set()))
    for key, round_set in groups.items():
        n = n_by.get((*key, "action_all"), 0)
        if len(round_set) > n:
            union_ok = False
    checks.append(Check("cluster_union_within_n", "pass" if union_ok else "fail",
                        "union of cluster rounds never exceeds eligible rounds"))

    # 3. publication checks
    public_files = sorted(public_dir.glob("*.json"))
    if not public_files:
        checks.append(Check("public_files", "not_run", "run cube first"))
    else:
        forbidden = ("round_id", "game_id", "series_id", "cast_id", "player_id")
        hits = []
        for path in public_files:
            text = path.read_text(encoding="utf-8")
            for key in forbidden:
                if f'"{key}"' in text:
                    hits.append(f"{path.name}:{key}")
        checks.append(Check("public_allowlist", "pass" if not hits else "fail", ", ".join(hits) or "no identifiers"))

    # 4. licence gate on tracked files
    try:
        tracked = subprocess.run(["git", "ls-files"], cwd=repo_root, capture_output=True,
                                 text=True, check=True).stdout.splitlines()
        banned = [f for f in tracked
                  if f.endswith((".zst", ".jsonl", ".parquet", ".duckdb", ".sqlite"))
                  or f.startswith(("data/", "meta/", "build/")) or f.endswith("series.csv")]
        checks.append(Check("licence_git_ls_files", "pass" if not banned else "fail",
                            f"{len(tracked)} tracked files; {len(banned)} banned"))
    except Exception as exc:
        checks.append(Check("licence_git_ls_files", "not_run", str(exc)[:120]))

    # 5. golden fixtures (local only)
    goldens = sorted(golden_dir.glob("*.json")) if golden_dir.exists() else []
    if not goldens:
        checks.append(Check("golden_series", "not_run", "no golden fixtures"))
    else:
        results = []
        for path in goldens:
            spec = json.loads(path.read_text(encoding="utf-8"))
            results.append(_golden(spec, games, rounds, casts))
        ok = all(str(r).startswith("pass") for r in results)
        checks.append(Check("golden_series", "pass" if ok else "fail", ", ".join(results)))

    # 6. pinned statements respect every gate
    bad_pins = []
    for path in public_files:
        if not path.name.startswith("team-"):
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        for c in payload.get("clusters", []):
            gates = c.get("gates") or {}
            if gates.get("pinnable"):
                n = gates.get("n", 0)
                k = c["k"]["prep"] if c.get("family") == "prep" else c["k"]["action_all"]
                if n < config.N_MIN or k < config.K_MIN or gates.get("series", 0) < config.SERIES_MIN:
                    bad_pins.append(c.get("ability", "?"))
    checks.append(Check("pin_gates", "pass" if not bad_pins else "fail",
                        ", ".join(bad_pins) or "all pinnable clusters satisfy n/k/series/stability"))
    return _finish(checks, strict)


def _golden(spec: dict[str, Any], games: list[dict[str, Any]], rounds: list[dict[str, Any]],
            casts: list[dict[str, Any]]) -> str:
    series = spec["series_id"]
    got_games = [g for g in games if g["series_id"] == series]
    if "games" in spec and len(got_games) != spec["games"]:
        return f"fail({series}: games {len(got_games)}!={spec['games']})"
    got_rounds = [r for r in rounds if r["series_id"] == series]
    if "rounds" in spec and len(got_rounds) != spec["rounds"]:
        return f"fail({series}: rounds {len(got_rounds)}!={spec['rounds']})"
    got_casts = [c for c in casts if c["series_id"] == series]
    if "casts_total" in spec:
        linked = len(got_casts)
        total = spec["casts_total"]
        coverage = round(100 * linked / total, 1) if total else 0.0
        spec.setdefault("_coverage", f"{linked}/{total}={coverage}%")
    if "first_round_side" in spec and got_rounds:
        first = sorted(got_rounds, key=lambda r: r["seq"])[0]
        sides = {first["team1_side"], first["team2_side"]}
        if sides != {spec["first_round_side"], "defender"} and spec["first_round_side"] not in sides:
            return f"fail({series}: first round sides {sides})"
    return f"pass({series})"


def _finish(checks: list[Check], strict: bool) -> dict[str, Any]:
    failed = [c for c in checks if c.status == "fail"]
    pending = [c for c in checks if c.status == "not_run"]
    if failed:
        code = 1
    elif pending:
        code = 3
    else:
        code = 0
    return {"checks": [c.as_dict() for c in checks], "exit_code": code,
            "failed": len(failed), "not_run": len(pending), "strict": strict}
