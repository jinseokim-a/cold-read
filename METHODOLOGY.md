# Methodology

Cold Read answers one coaching question with numbers a staff can defend:

> For this opponent, on this map and side, where do they cast the same utility from, over and over —
> and how strong is that evidence?

The release covers utility **cast** zones only. Operator profiling and counter-strat comparisons are
listed as later stages in the design document and are not part of this build.

## 1. Inputs

| Input | Use |
|---|---|
| `val/events_{series}.jsonl.zst` | series structure, maps, bounds, round boundaries, per-round sides, winners |
| `val-ability-supplements/{series}.jsonl.zst` | one row per ability cast: player, ability, slot, cast time, interpolated position, quality |
| `meta/games.csv`, `meta/rosters.csv` | game identity, `session_valid`, composition (agent per player per game) |

`config/corpus-core.json` names every series a build includes. The pipeline never discovers files by
globbing, so a build is reproducible from the list alone.

## 2. Rounds, phases and sides

- A round's action-phase clock starts at `round-ended-freezetime` (the end of freeze time).
- Rounds close at the next round's action start; the last round closes at the game's last event.
- Sides are read **per round** from `round-*.teams[].side`. The per-game side columns in
  `meta/games.csv` carry only the starting side and cannot express the half-time swap; they are
  used only as a cross-check. In this corpus the plant events confirm the per-round sides: every
  planted spike belonged to the team marked `attacker` in that round.
- Phases are kept apart and never summed:

| Phase | Window | Cast eligibility |
|---|---|---|
| `prep` | freeze start → action start | any cast in the buy window, including in-grid ones (sentinel setup happens here); the window is used only when its freeze timestamp is plausible |
| `0-20` | [0, 20) s after action start | `in_grid: true`, `quality: ok` |
| `20-40` | [20, 40) s | same |
| `40+` | [40, round end) | same |
| `action_all` | union of the three action phases | same |

`action_all` is a round union, not the sum of the three buckets, so a round with casts in two
buckets counts once. Buy-phase casts are never added to an action denominator.

- Games with `session_valid = false` are excluded from the whole build.
- Games rolled back by `series-!started-game` are dropped, and the drop is written to
  `build/skipped.json` with a reason.

## 3. What counts as a cast position

- The cast position is the supplement's `interpolated.position`, in centimetres.
- Casts whose `quality` is not `ok` are not used for zones; no nearest-frame substitution and no
  extrapolation.
- A cast whose timestamp falls in exactly one buy window enters `prep` for that round. This is
  where defensive setup happens, so prep is treated as its own family of zones rather than mixed
  into the action phases.
- A cast outside every buy window and action phase is excluded and reported, never attached to the
  nearest round.
- **No landing point is computed.** The feed does not record where a device or projectile lands, so
  every surface in the app says "cast from", never "placed at".

## 4. Denominators (`n`) and counts (`k`)

- `n` = eligible **team-rounds** for the selected team, map, side, agent and phase.
  A round is eligible when (a) the agent was in that team's composition for the game, and (b) the
  phase was observable in the round (the round lasted at least 20 s / 40 s for those phases, or a
  buy phase exists for `prep`). Rounds **without** a cast stay in `n`.
- `k` = distinct eligible rounds with at least one cast inside the zone, for the same filters.
  Repeated casts in one round count once.
- A round can belong to several zones; cluster `k` values therefore must not be added up. Only the
  union is bounded by `n`, and `coldread verify` checks that bound.

## 5. Zones

- Cast positions of one team × map × side × agent × ability are clustered with a union-find DBSCAN
  at **400 cm** radius in game units.
- A zone needs **≥ 5 distinct rounds**. Zones are ranked by round count; the app shows the top
  three per group.
- Zone centres are published as normalised `u, v` in [0, 1], computed from the map's median
  `bounds`. Map art is not used: the background is a 48 × 48 density silhouette of cast samples.

## 6. Publication gates

A zone may be pinned into a brief only when all four hold:

| Gate | Threshold (design default) |
|---|---|
| Sample | `n ≥ 20` |
| Count | `k ≥ 5` |
| Spread | contributing series ≥ 2 |
| Stability | leave-one-series-out keeps the zone: ≥ 5 rounds, centre moves ≤ 400 cm, still top 3 |

Failing zones remain in the explorer with the failing gate and its actual value. Percentages are
rendered only at `n ≥ 20`; below that the app shows `k/n` and a "sample below 20" label.

## 7. Stability check

For every zone, the pipeline removes one contributing series at a time and re-clusters the
remaining casts. The zone survives if a cluster within 400 cm of the original centre keeps at least
five rounds and stays among the three largest. The maximum observed centre shift is published next
to the zone, so a coach can see how much the zone moves when a series is removed.

## 8. Limits worth stating out loud

- **1 Hz movement.** Every VCT Americas 2025 series (which is all 19 Cloud9 series in this corpus)
  carries movement samples once per second instead of five. Cast positions there are therefore
  coarser; the app carries a permanent notice and the method does not claim sub-metre precision.
- **Coverage, not prediction.** A zone is a description of where casts happened in the past. The
  build makes no claim about win probability, intent, or how a team will play next.
- **Observation, not purchase.** Operator possession is out of scope here; when it lands it is a
  confirmed lower bound, never a buy rate.
- **Excluded casts.** Casts that cannot be attached to exactly one round are counted and reported
  (`build/ingest-summary.json`) rather than guessed into a round.

## 9. Reproducing the numbers in this build

```bash
export STL_DATA_DIR=/path/to/stl-hackathon-2026-grid-starter
coldread ingest --data "$STL_DATA_DIR" --corpus config/corpus-core.json --out build
coldread derive --parquet build/parquet --out build/derived
coldread cube   --derived build/derived --out web/public/data
coldread verify --data "$STL_DATA_DIR" --derived build/derived --strict
```

The demo statement used by the app, the verification scenario and the video comes from
`config/demo-manifest.json` (team, map, side, agent, ability, phase). Changing that file changes
all three together, which is the point: no screen invents its own filter set.

## 10. Verification results

See `docs/verification.md` for the report of the build that produced this repository: checks run,
counts, exclusions and what was not run.
