"""Pipeline tests that need no licensed data.

They build a synthetic starter repository, run ingest → derive → cube and assert the contracts
PRD v0.2 states: phase separation, eligibility denominators, cluster bookkeeping, publication
allowlist and the licence gate.
"""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from coldread import config, cube, derive, ingest, verify  # noqa: E402
from tests import fixtures  # noqa: E402


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> dict[str, pathlib.Path]:
    root = tmp_path_factory.mktemp("synthetic")
    data = fixtures.write(root)
    corpus = root / "corpus.json"
    corpus.write_text(json.dumps({"series_ids": ["9990001"]}), encoding="utf-8")
    build = root / "build"
    ingest.run(data, corpus, build)
    derive.run(build / "parquet", build / "derived")

    demo = root / "demo.json"
    demo.write_text(json.dumps({"team_ids": ["10"], "map": "lotus", "side": "defender",
                                "agent": "vyse", "ability": "razorvine", "phase": "action_all"}),
                    encoding="utf-8")
    public = root / "public"
    cube.run(build / "parquet", build / "derived", public, demo)
    return {"root": root, "data": data, "build": build, "public": public}


def test_ingest_tables(built: dict[str, pathlib.Path]) -> None:
    summary = json.loads((built["build"] / "ingest-summary.json").read_text(encoding="utf-8"))
    assert summary["stats"]["series"] == 1
    assert summary["stats"]["games"] == 1
    assert summary["stats"]["rounds"] == 6
    assert summary["stats"]["casts"] == 36


def test_phase_split_keeps_prep_out_of_action(built: dict[str, pathlib.Path]) -> None:
    rows = derive_rows(built, "casts")
    phases = {r["phase"] for r in rows}
    # Buy-phase casts may be reported in-grid (sentinel setup before the barrier drops), so prep
    # is a phase of its own. What must never happen is a prep cast counted inside an action phase.
    assert {"0-20", "20-40", "40+"} <= phases
    assert all(r["in_grid"] for r in rows if r["phase"] != "prep")
    assert all(r["clock_s"] >= 0 for r in rows if r["phase"] != "prep")


def test_eligibility_counts_rounds_without_casts(built: dict[str, pathlib.Path]) -> None:
    rows = [r for r in derive_rows(built, "eligibility") if r["team_id"] == "10" and r["agent"] == "vyse"]
    assert len(rows) == 6  # every round counts, cast or not
    assert all(r["elig_action_all"] for r in rows)


def test_cluster_k_never_exceeds_n(built: dict[str, pathlib.Path]) -> None:
    clusters = derive_rows(built, "clusters")
    assert clusters, "synthetic fixture should produce at least one cluster"
    for c in clusters:
        assert 0 < c["rounds_action"] <= c["n_action"]


def test_public_files_have_no_identifiers(built: dict[str, pathlib.Path]) -> None:
    for path in built["public"].glob("*.json"):
        text = path.read_text(encoding="utf-8")
        for forbidden in ("round_id", "game_id", "series_id", "player_id", "cast_id"):
            assert f'"{forbidden}"' not in text, f"{path.name} leaks {forbidden}"


def test_demo_manifest_used_for_team_files(built: dict[str, pathlib.Path]) -> None:
    index = json.loads((built["public"] / "index.json").read_text(encoding="utf-8"))
    assert [t["team_id"] for t in index["teams"]] == ["10"]
    assert index["demo"]["map"] == "lotus"


def test_verify_reports_gate_state(built: dict[str, pathlib.Path]) -> None:
    report = verify.run(built["data"], built["build"] / "derived", built["public"], True,
                        built["root"], built["root"] / "no-golden")
    names = {c["check"]: c["status"] for c in report["checks"]}
    assert names["round_key_unique"] == "pass"
    assert names["public_allowlist"] == "pass"
    assert names["golden_series"] == "not_run"  # no fixture here
    assert report["exit_code"] == 3


def test_low_sample_never_pinnable(built: dict[str, pathlib.Path]) -> None:
    team = json.loads((built["public"] / "team-blue-test-10.json").read_text(encoding="utf-8"))
    for cluster in team["clusters"]:
        gates = cluster["gates"]
        if gates["n"] < config.N_MIN or gates["k"] < config.K_MIN:
            assert gates["pinnable"] is False


def derive_rows(built: dict[str, pathlib.Path], table: str) -> list[dict]:
    import pyarrow.parquet as pq
    path = built["build"] / "derived" / f"{table}.parquet" if table != "casts" else built["build"] / "parquet" / "casts.parquet"
    if not path.exists() or path.stat().st_size == 0:
        return []
    return pq.read_table(path).to_pylist()
