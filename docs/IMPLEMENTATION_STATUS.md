# Implementation status

## Completed scope

- [x] Review the problem statement, project brief, and both versions of the plan before coding.
- [x] Move all four source documents into `docs/` and verify their contents with SHA-256 before and after the move.
- [x] Initialize Git on `main`, ignore environments, credentials, caches, and generated evidence.
- [x] Create a Python 3.12.16 virtual environment and record tested development dependency versions.
- [x] Store six synthetic approvals with independent reviewed promises and unchanged raw tool arguments.
- [x] Implement original, broken, and fixed adapters using old and new catalog fixtures.
- [x] Record simulated effects only in memory, with explicit holds for missing business data.
- [x] Add the basic comparator needed for the first-session regression test.
- [x] Add human-readable and JSON demonstration commands plus an expected example report.

## Validation

Verified on Windows with Python 3.12.16 and pytest 9.2.0:

```text
.\.venv\Scripts\python.exe -m pytest -q --tb=short
112 passed in 5.28s

.\.venv\Scripts\python.exe -m pip check
No broken requirements found.
```

- All 24 approved outcomes for the broken candidate match the brief's independent table. The corresponding 24 outcomes for the fixed candidate match the independently recorded repair table.
- All six requests reject without actions under every adapter/catalog combination.
- F-12 resolves to one piece with the original adapter and twelve with the broken adapter using identical raw arguments.
- The broken demonstration has four final mismatches; the fixed demonstration has zero. Neither baseline fixture requires a final hold.
- Missing SKUs and unavailable units return explicit holds without actions. Invalid quantities, unsupported schemas and versions, duplicate IDs, and malformed JSON are errors.
- The comparator catches changes to each reviewed field, missing or duplicate actions, and attempted actions after rejection.
- Input records and fixture files remain unchanged; repeat demonstrations are deterministic. An in-process test blocks socket creation while both demonstrations run successfully.
- Human-readable and JSON commands work, the JSON matches the checked-in sample report, and invalid commands or inputs return exit 2.
- A secondary run on the system Python 3.13.2 interpreter also passed all 112 tests.

Package-index installation did not complete in this environment. The Python 3.12 environment was bootstrapped from the six compatible pure-Python distributions already installed locally. Their metadata requirements pass `pip check`; their exact versions match `requirements-dev.txt`. Installing those pins afresh from an external index was not verified. The application itself has no third-party dependencies.

## Next phase

Phase 2: add `replay.py`, expected manifests for all version sets and both decisions, exact key and multiplicity checks, run and snapshot binding, invalid-evidence handling, failure classifications, endpoint safety, the third carrier component, and release policy tests.

The current demonstration is not a release gate. No planner, real workflow engine, cloud integration, or benchmark has been implemented.
