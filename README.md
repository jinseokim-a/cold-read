# Cold Read

Cold Read is a pre-match scouting tool for VALORANT coaching staff. Pick an opponent, a map, a
side and an agent, and it shows where that opponent's players repeatedly stood when they cast a
given ability. Every statement carries its round count and denominator. A coach can pin the
statements that pass four evidence gates into a brief and export it as a one-page PDF for
players.

Built for the Cloud9 × JetBrains Sky's The Limit Hackathon 2026, Category 1 (VAL/GC): VALORANT
Tactical Scouting, Utility Placement & Operator Profiler. This release is the P0 scope of the
design: the utility cast-zone atlas, the brief and the PDF. Mirror (our own team's habits),
Operator Radar and Counter Sheet are planned later stages and are not in this build.

- Author: Jinseo Kim
- Live demo: https://jinseokim-a.github.io/cold-read/
- Demo video: https://youtu.be/34E7eerNDOQ
- Devpost entry: https://devpost.com/software/cold-read-jkspcr
- Code licence: MIT (`LICENSE`). The GRID match data is not in this repository and remains under
  the hackathon data licence; see `DATA-LICENSE.md`.

## What a statement looks like

This is the demo statement from `config/demo-manifest.json`, as it appears in
`web/public/data/team-nrg-97.json`:

> NRG cast Vyse Razorvine from this zone during the buy phase in 50 of 105 eligible rounds (48%),
> confirmed in 9 series (Lotus, defence).

`k = 64` is the number of distinct rounds with a cast in the zone. `n = 105` is every NRG
defence round on Lotus with Vyse in the composition, including rounds where Razorvine was never
cast. Before reading anything into this statement, see the round-attribution limitation under
"What is not verified" below.

The app lets you pin a zone into the brief only when it passes all four gates. The thresholds
are design defaults in `pipeline/coldread/config.py`, not values fitted to data.

| Gate | Rule |
|---|---|
| Sample | `n ≥ 20` eligible team-rounds |
| Count | `k ≥ 5` distinct rounds in the zone |
| Spread | casts in the zone come from at least 2 series |
| Stability | drop any one contributing series and a zone of at least 5 rounds still sits within 400 cm of the original centre |

A zone that fails a gate stays visible with the failing value beside it. The Pin button is
disabled for it. Percentages appear only when `n ≥ 20`; below that the app shows `k/n` and the
label "sample below 20".

## What it does not claim

The supplement records where the player stood when they cast, not where the device or projectile
ended up. The app therefore says "cast from this zone" and never "placed here". It does not
predict what a team will do next, it does not estimate win rates, and it makes no purchase or
Operator claims. There is no chatbot.

The map background is not game art. It is a 48 × 48 grid of cast counts per map, drawn from the
cast positions in this build. The repository contains no Riot imagery, callout art or logos.

## Get the data

The pipeline reads the official starter repository. Keep that repository outside this one:

```
hackathon/
├── stl-hackathon-2026-grid-starter/   ← official data, never committed
└── coldread/                          ← this repository
```

```bash
git clone --filter=blob:none --sparse https://github.com/cloud9esports/stl-hackathon-2026-grid-starter.git
cd stl-hackathon-2026-grid-starter
git sparse-checkout set val val-ability-supplements meta
export STL_DATA_DIR=$PWD
```

`config/corpus-core.json` lists the 44 series this build reads. The pipeline never globs the
data directory, so the list alone defines the corpus. 19 of the 44 series involve NRG, the demo
team; the rest include the three golden series used by `verify`.

## Run it

From the repository root, with Python 3.11 or later and Node.js:

```bash
python3 -m pip install -e .
export STL_DATA_DIR=/absolute/path/to/stl-hackathon-2026-grid-starter

coldread ingest --data "$STL_DATA_DIR" --corpus config/corpus-core.json --out build
coldread derive --parquet build/parquet --out build/derived
coldread cube   --derived build/derived --out web/public/data
coldread verify --data "$STL_DATA_DIR" --derived build/derived --strict

cd web && npm install && npm run build && cd ..
coldread serve --root web/dist --port 4173
```

`ingest` writes local parquet tables under `build/`. `derive` computes eligibility, zones and
stability. `cube` writes the public JSON the app reads. It publishes only the teams listed in
`team_ids` in `config/demo-manifest.json`; its `--teams` flag is accepted but currently ignored.
`ingest` and `verify` stop with an error if `STL_DATA_DIR` does not contain `val/series.csv`;
the other commands read only `build/` or `web/`.

To see the round-level rows behind one zone, run this locally:

```bash
coldread evidence --cluster "97|lotus|defender|vyse|razorvine|1"
```

It prints up to 20 rows by default (`--limit` changes that). The rows carry round identifiers
and coordinates and are read from `build/derived/evidence.parquet`, which is never committed or
published. The public app shows only aggregates.

The synthetic tests need no data:

```bash
python3 -m pip install pytest
python3 -m pytest pipeline/tests -q      # 8 tests
```

## Layout

```
pipeline/coldread/   ingest, derive, cube, verify, serve, evidence (cli.py)
pipeline/tests/      synthetic GRID-shaped fixtures and 8 pipeline tests
tests/golden/        expected game and round counts for three series (local gate)
web/                 TypeScript + Canvas 2D static app; PDF export with jsPDF
config/              corpus list; demo manifest read by `cube` and the app's first screen
docs/                CI definition (not yet active) and the PyCharm inspection evidence
```

## What is verified

`coldread verify` runs 11 checks over the local tables and the public files. It exits 0 when all
pass, 1 when any fails, and 3 when a check could not run, so a missing input never reads as a
pass. On the build in `web/public/data` (generated 2026-12-12), all 11 pass:

| Check | What it tests |
|---|---|
| `tables_present` | games, rounds, round players and casts exist |
| `round_key_unique` | no two rounds share a key |
| `sides_opposite` | every round has one attacker and one defender |
| `session_valid_only` | no cast comes from a game with `session_valid = false` |
| `cast_id_unique` | no cast appears twice |
| `k_within_n` | each zone's evidence rounds are between 1 and `n` |
| `cluster_union_within_n` | the union of a group's zone rounds never exceeds `n` |
| `public_allowlist` | no public JSON contains `round_id`, `game_id`, `series_id`, `cast_id` or `player_id` |
| `licence_git_ls_files` | no tracked file is a data file (`.zst`, `.jsonl`, `.parquet`, `.duckdb`, `.sqlite`, `series.csv`) or sits under `data/`, `meta/` or `build/` |
| `golden_series` | game and round counts for series 2748750, 2819676 and 2972877 match `tests/golden/` |
| `pin_gates` | every zone marked pinnable has `n ≥ 20`, `k ≥ 5` and at least 2 series |

Despite its name, `public_allowlist` scans for forbidden keys; it does not enforce an allowlist.
`pin_gates` does not recompute stability; it trusts the flag written by `derive`. The `--strict`
flag is recorded in the report but does not change any outcome yet.

The golden counts in `tests/golden/` were produced by `tests/make_golden.py`, a separate reader
of the raw feed that shares no code with the pipeline. They were not counted by hand. The fixture
files also record total supplement casts and first-round sides, but `verify` compares only games
and rounds.

## What is not verified

- **Round attribution of late casts.** A cast is placed in the round whose buy window or action
  phase contains its timestamp. Buy-window casts belong to the round that is about to start, which
  is what a defensive setup is; a cast that falls outside every window (before the first round, or
  after the last action phase ends) is excluded and counted under `no_round` in
  `build/ingest-summary.json` (757 casts in the current build). Where a freeze timestamp is not
  plausible (a restart can leave one far before its action phase), the buy window is not trusted
  and the cast is excluded rather than guessed.
- **Buy-phase zones are separate zones.** Prep casts are clustered on their own, so a prep zone and
  an action zone never share a denominator or a k. The demo statement above is a prep zone: the
  utility is placed before the barrier drops, which is where sentinel setup lives.
- **No user testing.** No coach has used the tool. The design's time targets (95 minutes of
  preparation, 20 minutes on match day) are unmeasured.
- **No hand-counted golden values,** as noted above.
- **No CI run.** `docs/ci-workflow.yml` defines the CI job, but it is not installed under
  `.github/workflows/`, so it has never run. The tests and the two pre-commit scripts have been
  run locally.
- **Performance.** The design's targets for build time and filter latency were not measured. The
  three public JSON files total about 277 KB.

## JetBrains

PyCharm Community 2024.3.5 ran its inspection engine headless over the Python code in three
passes. Two real findings were fixed between passes. `TOOLING.md` has the details and what was
not used; the final reports are in `docs/jetbrains/`.
