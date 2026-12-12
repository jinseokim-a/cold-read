# Cold Read

A pre-match scouting desk for professional VALORANT and Game Changers coaching staff. A coach
picks an opponent, a map and a side; Cold Read shows where that opponent's players have cast the
same utility from, repeatedly, across series — and gives every statement an evidence count you
can defend in a team meeting.

Built for the **Cloud9 × JetBrains: Sky's The Limit Hackathon 2026**, Category 1 (VAL/GC):
VALORANT Tactical Scouting, Utility Placement & Operator Profiler. This release is the P0 scope:
utility cast zones, a reviewable brief, and a one-page PDF for players.

- Author: Jinseo Kim
- Live demo: see the Devpost submission for the link
- Licence: MIT for the code (`LICENSE`); the GRID match data is **not** included and is governed
  by Cloud9's hackathon licence (`DATA-LICENSE.md`)

## What it answers

> NRG, Lotus, defence, Vyse Razorvine — the same cast zone in 64 of 105 eligible rounds,
> confirmed in 10 series, stable when any single series is removed.

Every number carries its denominator. A statement is only *pinnable* into a brief when it passes
all four gates:

| Gate | Rule |
|---|---|
| Sample | `n ≥ 20` eligible team-rounds |
| Count | `k ≥ 5` distinct rounds in the zone |
| Spread | the zone is supported by ≥ 2 series |
| Stability | leave-one-series-out keeps the zone (≥ 5 rounds, centre within 400 cm, top 3) |

Below a gate the app still shows the row, with the failing gate and its actual value. It never
renders a percentage without `k/n`.

## What it deliberately does not do

- **No landing points.** The data records where an ability was *cast*, not where the device or
  projectile ended up. The app never says "they place a trap here"; it says "they cast from here".
- **No chatbot.** The output is a fixed set of visual statements with filters, as the category
  brief asks.
- **No purchase rates.** Operator possession (P1, not in this release) is a confirmed lower
  bound, never a buy rate.
- **No Riot art.** The map background is a density silhouette built from positional samples; the
  repository ships no game imagery, callout art or logos.

## Data

The pipeline reads the official starter repository, which must stay **outside** this project:

```
hackathon/
├── stl-hackathon-2026-grid-starter/   ← official data (never committed)
└── coldread/                          ← this repository
```

```bash
git clone --filter=blob:none --sparse https://github.com/cloud9esports/stl-hackathon-2026-grid-starter.git
cd stl-hackathon-2026-grid-starter && git sparse-checkout set val val-ability-supplements meta
export STL_DATA_DIR=$PWD/..
```

`config/corpus-core.json` lists exactly which series a build includes. Nothing is discovered by
globbing the data directory.

## Run it

```bash
python3 -m pip install -e .
export STL_DATA_DIR=/absolute/path/to/stl-hackathon-2026-grid-starter

coldread ingest --data "$STL_DATA_DIR" --corpus config/corpus-core.json --out build
coldread derive --parquet build/parquet --out build/derived
coldread cube   --derived build/derived --out web/public/data
coldread verify --data "$STL_DATA_DIR" --derived build/derived --strict   # 0 pass, 3 not run, 1 fail

cd web && npm install && npm run build
coldread serve --root web/dist --port 4173
```

`coldread evidence --cluster "<team_id>|lotus|defender|vyse|razorvine|1"` prints the local
round-level rows behind one zone. That drawer is local-only: public builds carry aggregates, not
round identifiers or per-round coordinates.

## Layout

```
pipeline/coldread/   ingest → derive → cube → verify → serve
pipeline/tests/      synthetic fixtures (run in CI without the data)
tests/golden/        hand-checked expectations for three series (local gate)
web/                 TypeScript + Canvas SPA, static, no server
config/              corpus list and the demo manifest used by CLI, UI, tests and video
docs/                methodology, tooling notes, verification report
```

## Verification

`coldread verify --strict` checks schema invariants (round keys, opposite sides, `session_valid`
only), aggregate invariants (`0 < k ≤ n`, cluster union ≤ n), the publication allowlist (no round,
game, series, player or cast identifiers in public files), the licence gate (`git ls-files`), the
golden series, and the gate consistency of every pinnable statement.

Exit code 3 means a check could not run — for example the golden fixtures need the data. It is
never reported as a pass.

## JetBrains

See `TOOLING.md` for what was actually used, with evidence paths.
