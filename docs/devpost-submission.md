# Devpost submission draft — Cold Read

Paste-ready text for the Cloud9 × JetBrains "Sky's The Limit" 2026 submission form.
Category: **Category 1 (VAL/GC) — VALORANT Tactical Scouting, Utility Placement & Operator Profiler**

## Project name

Cold Read

## Elevator pitch (tagline)

A pre-match scouting desk that shows where an opponent repeatedly casts the same utility, with the
round count and series count behind every zone.

## Thumbnail

Use `hackathons/cloud9-valorant/coldread/web/public/social-card.png` (1200×630) if a file is asked
for; otherwise capture the app header + lead statement.

## About the project (markdown)

### What it does

Cold Read is a scouting desk for VALORANT coaches. Pick an opponent, a map, a side and an agent,
and it shows the zones that team repeatedly casts a given utility from — with the evidence attached.

A statement looks like this:

> NRG cast Vyse Razorvine from this zone during the buy phase in 50 of 105 eligible rounds (48%),
> confirmed in 9 series.

`k = 50` counts distinct rounds with a cast inside the zone. `n = 105` counts every NRG defence
round on Lotus where Vyse was in the composition, including the rounds where the utility was never
cast. The zone is stable when any single contributing series is removed.

A coach pins the statements that clear four gates into a brief, assigns them to roles, and exports
a one-page PDF for the players. Each line keeps its counts, the phase, the stability result, the
method version and a link back to the same aggregate view.

### How we built it

- **Pipeline (Python).** Streams the official GRID series feeds and the ability supplement without
  ever writing a decompressed copy to disk. It normalises rounds (action clock, per-round sides,
  rollbacks, `session_valid`), attaches every cast to exactly one round and one phase, then clusters
  cast positions (union-find DBSCAN, 400 cm) per team × map × side × agent × ability × phase family.
- **Gates.** A zone can be pinned only when `n ≥ 20`, `k ≥ 5`, at least two series contribute, and
  a leave-one-series-out re-clustering keeps a zone within 400 cm of the original centre.
- **Site (TypeScript, Canvas, no server).** A static SPA reads precomputed aggregates. Filters live
  in the URL, the map background is a density silhouette built from positional samples (no game
  art), and every heatmap cell carries its sample count.
- **PDF.** jsPDF measures the whole brief before drawing: if it would not fit one page, nothing is
  exported and the UI says which statement overflowed. Font sizes never shrink and statements are
  never truncated.
- **Release gate.** `coldread verify --strict` checks schema invariants, aggregate invariants
  (`0 < k ≤ n`, cluster union ≤ n), the publication allowlist (no round, game, series, player or
  cast identifiers in public files) and the licence gate.

### Challenges we ran into

The three that changed the product:

1. **Buy-phase setup was being counted in the wrong round.** GRID reports sentinel setup casts
   (tripwires, razorvine) inside the freeze time before a round. Attributing them to the previous
   round's action phase produced a zone with the right location and the wrong denominator. Buy-phase
   casts are now their own family of zones — which is exactly where defensive setup lives.
2. **Sides are per round, not per game.** `meta/games.csv` carries one side per team per game and
   cannot express the half-time swap. Sides are read from each round's state; the plant events in
   the corpus confirm every planted spike belonged to the team marked `attacker` that round.
3. **A cast position is not a device position.** The feed does not say where utility lands, so we
   removed every landing estimate from the scope and the wording. The tool says "cast from here" on
   every screen and export.

### What we learned

A scouting claim is only as good as its denominator. Most of the engineering went into deciding
which rounds are allowed into `n`, not into drawing heatmaps.

### What's next

Operator possession (confirmed lower bound, never a buy rate), a self-scouting mirror for Cloud9's
own habits, and counter-strat comparisons once the same-site comparison group can be validated.

### Built with

python, pyarrow, zstandard, typescript, vite, canvas, jspdf, pytest, pycharm

## Links

- Live demo: https://jinseokim-a.github.io/cold-read/
- Source: https://github.com/jinseokim-a/cold-read (MIT)
- Demo video: https://youtu.be/34E7eerNDOQ
- Methodology: https://github.com/jinseokim-a/cold-read/blob/main/METHODOLOGY.md
- Tooling: https://github.com/jinseokim-a/cold-read/blob/main/TOOLING.md

## Data note (for the submission form if asked)

Official GRID VALORANT series feeds provided for the hackathon. The data is not redistributed:
the repository ships code, docs and aggregate counts only, and `coldread verify` refuses to publish
a file containing round, game, series, player or cast identifiers.
