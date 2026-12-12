# PyCharm inspection evidence

Produced by PyCharm Community 2024.3.5 (build PC-243.26053.29) running headless:

```
bin/inspect.sh <project> .idea/inspectionProfiles/cold_read.xml <output> -v2
```

Scope: `pipeline/coldread/*.py`, `pipeline/tests/*.py`, `scripts/*.py`.

| File | What it holds |
|---|---|
| `profile-cold_read.xml` | the inspection profile used (also at `.idea/inspectionProfiles/cold_read.xml`) |
| `PyShadowingNamesInspection.xml` | final state: no problems |
| `PyUnusedLocalInspection.xml` | final state: no problems (file absent means clean) |
| `PyInterpreterInspection.xml` | 11 unresolved-import reports: the headless run has no Python interpreter configured, so `pyarrow`, `zstandard` and local packages are unresolved. Not code defects |
| `SpellCheckingInspection.xml` | 43 spelling hits on esports terms (`razorvine`, `vyse`, `valorant`, …) |

Findings that were real and fixed in the same session:

1. `verify.py` — unused `data_dir` parameter: now gates the run on the starter repository being
   present (`data_dir_present` check).
2. `cube.py` — a lambda parameter shadowed an outer loop variable: renamed.
3. `derive.py` — two `lambda c` closures shadowed the enclosing `c`: renamed to `cluster`.

The earlier runs that produced these findings are not kept; this directory holds the final state,
which is the one that ships.
