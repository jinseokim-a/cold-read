"""Synthetic GRID-shaped fixtures so CI can run without licensed data.

The events use invented teams, players, agents and numbers. They reproduce the envelope and
event shape the pipeline depends on, nothing else.
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import zstandard


def _envelope(seq: int, occurred: dt.datetime, events: list[dict]) -> dict:
    return {
        "id": f"env-{seq}",
        "correlationId": "synthetic",
        "occurredAt": occurred.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z",
        "seriesId": "9990001",
        "sequenceNumber": seq,
        "events": events,
    }


def build_feed() -> list[dict]:
    t0 = dt.datetime(2026, 1, 1, 12, 0, 0)
    out = [_envelope(1, t0, [{"id": "start", "type": "grid-started-feed", "actor": {}, "action": "",
                              "target": {}}])]
    seq = 2
    game_id = "game-1"
    out.append(_envelope(seq, t0 + dt.timedelta(seconds=10), [{
        "id": "g-start", "type": "series-started-game", "includesFullState": True,
        "actor": {"type": "series", "id": "9990001", "state": {"id": "9990001", "games": [{
            "id": game_id, "type": "game", "map": {"name": "lotus", "bounds": {
                "min": {"x": 0, "y": 0}, "max": {"x": 10000, "y": 10000}}},
            "teams": [{"id": "10", "name": "Blue Test", "side": "defender"},
                      {"id": "20", "name": "Red Test", "side": "attacker"}]}]}},
        "action": "started", "target": {"type": "game"}}]))
    seq += 1
    for round_no in range(1, 7):
        freeze = t0 + dt.timedelta(seconds=20 + (round_no - 1) * 60)
        action = freeze + dt.timedelta(seconds=30)
        out.append(_envelope(seq, freeze, [{
            "id": f"r{round_no}-freeze", "type": "round-started-freezetime", "includesFullState": True,
            "actor": {"type": "round", "id": f"round-{round_no}", "state": {
                "id": f"round-{round_no}", "type": "round", "sequenceNumber": round_no,
                "teams": [{"id": "10", "side": "defender"}, {"id": "20", "side": "attacker"}]}},
            "action": "started", "target": {"type": "freezetime"}}]))
        seq += 1
        out.append(_envelope(seq, action, [{
            "id": f"r{round_no}-action", "type": "round-ended-freezetime", "includesFullState": True,
            "actor": {"type": "round", "id": f"round-{round_no}", "state": {
                "id": f"round-{round_no}", "type": "round", "sequenceNumber": round_no,
                "teams": [{"id": "10", "side": "defender"}, {"id": "20", "side": "attacker"}]}},
            "action": "ended", "target": {"type": "freezetime"}}]))
        seq += 1
        out.append(_envelope(seq, action + dt.timedelta(seconds=50), [{
            "id": f"r{round_no}-won", "type": "team-won-round",
            "actor": {"type": "round", "id": f"round-{round_no}", "state": {"id": f"round-{round_no}"}},
            "action": "won", "target": {"type": "team", "id": "10", "state": {"id": "10"}}}]))
        seq += 1
    out.append(_envelope(seq, t0 + dt.timedelta(minutes=5), [{
        "id": "end", "type": "grid-ended-feed", "actor": {}, "action": "", "target": {}}]))
    return out


def build_supplement() -> list[dict]:
    t0 = dt.datetime(2026, 1, 1, 12, 0, 0)
    rows = []
    for round_no in range(1, 7):
        action = t0 + dt.timedelta(seconds=20 + (round_no - 1) * 60 + 30)
        for offset in (3, 8, 12, 25, 33, 45):
            rows.append({
                "series_id": "9990001",
                "game_id": "game-1",
                "grid_event_id": f"cast-{round_no}-{offset}",
                "in_grid": True,
                "occurred_at": (action + dt.timedelta(seconds=offset)).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z",
                "player_id": "101",
                "ability": "razorvine",
                "slot": "GRENADE",
                "charges_consumed": 1,
                "frame_before": None,
                "frame_after": None,
                "interpolated": {"weight": 0.5, "position": {"x": 4000 + offset * 5, "y": 4200, "z": 0},
                                 "view": {"x": 1, "y": 0, "z": 0}, "velocity": {"x": 0, "y": 0, "z": 0}},
                "quality": "ok",
            })
    return rows


def write(root: pathlib.Path) -> pathlib.Path:
    """Write a synthetic starter repository layout and return its path."""
    data = root / "synthetic-data"
    (data / "val").mkdir(parents=True, exist_ok=True)
    (data / "val-ability-supplements").mkdir(parents=True, exist_ok=True)
    (data / "meta").mkdir(parents=True, exist_ok=True)

    with zstandard.open(str(data / "val" / "events_9990001_grid.jsonl.zst"), "wt", encoding="utf-8") as handle:
        for env in build_feed():
            handle.write(json.dumps(env) + "\n")
    with zstandard.open(str(data / "val-ability-supplements" / "9990001.jsonl.zst"), "wt", encoding="utf-8") as handle:
        for row in build_supplement():
            handle.write(json.dumps(row) + "\n")

    (data / "val" / "series.csv").write_text(
        "series_id,event,stage,scheduled_start,teams,file,ability_supplement\n"
        "9990001,Synthetic Cup,Group,2026-01-01T12:00:00Z,Blue Test vs Red Test,"
        "val/events_9990001_grid.jsonl.zst,val-ability-supplements/9990001.jsonl.zst\n",
        encoding="utf-8")
    (data / "meta" / "games.csv").write_text(
        "title,series_id,game_id,game_number,map,patch,started_at,finished,winner_team_id,team1_id,"
        "team1_name,team1_side,team1_score,team2_id,team2_name,team2_side,team2_score,session,session_valid\n"
        "val,9990001,game-1,1,lotus,12.00,2026-01-01T12:00:10.000Z,True,10,10,Blue Test,defender,3,"
        "20,Red Test,attacker,0,1,True\n", encoding="utf-8")
    (data / "meta" / "teams.csv").write_text(
        "title,team_id,name,other_names,series_count,events,first_seen,last_seen\n"
        "val,10,Blue Test,,1,Synthetic Cup,2026-01-01T12:00:00Z,2026-01-01T12:05:00Z\n"
        "val,20,Red Test,,1,Synthetic Cup,2026-01-01T12:00:00Z,2026-01-01T12:05:00Z\n",
        encoding="utf-8")
    (data / "meta" / "players.csv").write_text(
        "title,player_id,name,other_names,latest_team_id,latest_team_name,team_ids,series_count,first_seen,last_seen\n"
        "val,100,BlueOne,,10,Blue Test,10,1,2026-01-01T12:00:00Z,2026-01-01T12:05:00Z\n",
        encoding="utf-8")
    roster_rows = ["title,series_id,game_id,game_number,team_id,team_name,side,player_id,player_name,"
                   "character_id,character_name,participation_status,session"]
    for i, agent in enumerate(["vyse", "omen", "sova", "jett", "killjoy"], start=1):
        roster_rows.append(f"val,9990001,game-1,1,10,Blue Test,defender,10{i},Blue{i},{agent},{agent},active,1")
    for i, agent in enumerate(["raze", "viper", "fade", "neon", "cypher"], start=1):
        roster_rows.append(f"val,9990001,game-1,1,20,Red Test,attacker,20{i},Red{i},{agent},{agent},active,1")
    (data / "meta" / "rosters.csv").write_text("\n".join(roster_rows) + "\n", encoding="utf-8")
    (data / "meta" / "characters.csv").write_text(
        "title,character_id,name,games_played\nval,vyse,Vyse,1\nval,omen,Omen,1\n", encoding="utf-8")
    (data / "meta" / "tournaments.csv").write_text(
        "title,tournament_id,tournament_name,event,event_tournament_id,stage,series_count,first_scheduled,last_scheduled\n"
        "val,1,Synthetic Cup,Synthetic Cup,1,Group,1,2026-01-01T12:00:00Z,2026-01-01T12:00:00Z\n",
        encoding="utf-8")
    return data


if __name__ == "__main__":
    path = write(pathlib.Path(__file__).resolve().parent)
    print(path)
