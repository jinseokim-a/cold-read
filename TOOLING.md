# Tooling

What was actually used to build Cold Read, and what each tool did. Anything not used is not
listed.

## PyCharm Community 2024.3.5

- Installed the Linux tar distribution and ran its inspection engine headless:
  `bin/inspect.sh <project> .idea/inspectionProfiles/cold_read.xml <out> -v2`.
- The profile (`.idea/inspectionProfiles/cold_read.xml`) enables the Python inspections that
  matter for this codebase: unresolved references, unbound locals, argument lists, type checker,
  unused locals, shadowing, broad exception, redundant parentheses, PEP 8 naming.
- Findings were not just archived, they were fixed: see `docs/jetbrains/README.md` for the three
  code changes (unused parameter, two shadowed names). The final XML reports are committed.
- The run is repeatable: `bash docs/jetbrains/run.sh` rebuilds the same report from a clean copy.

## TypeScript compiler and Vite

The static app is type-checked with `tsc --noEmit` (strict mode, `noUnusedLocals`,
`noUnusedParameters`) and bundled with Vite. This is the same check `npm run build` runs in CI.

## Python tooling

- `pyarrow` writes the normalised parquet tables; `zstandard` streams the GRID feeds without ever
  writing a decompressed copy to disk.
- `pytest` runs the synthetic-fixture pipeline tests.
- The release gate is our own `coldread verify`, wired into `scripts/check_no_data.py` and
  `scripts/check_public_files.py` for the pre-commit hook and CI.

## What is not claimed

- No JetBrains IDE was used interactively for this build; the GUI work happened elsewhere.
- DataGrip and WebStorm were not run. SQL exploration was done with ad-hoc Python over the
  parquet tables, and the web app was checked with `tsc` and a built-bundle smoke test.
- The bonus "AI-powered workflow" track is not entered, because the honest story would be thin.

## Reproducing the PyCharm step

```bash
# once
curl -L -o pycharm.tar.gz https://download.jetbrains.com/python/pycharm-community-2024.3.5.tar.gz
tar -xzf pycharm.tar.gz

# every run (from the repository root)
mkdir -p ../inspect && cp -r pipeline scripts .idea ../inspect/
cd ../inspect && /path/to/pycharm/bin/inspect.sh "$PWD" \
  "$PWD/.idea/inspectionProfiles/cold_read.xml" "$PWD/out" -v2
```

Expected final state: zero Python inspection problems apart from unresolved imports (no
interpreter configured) and spelling hits on esports terms.
