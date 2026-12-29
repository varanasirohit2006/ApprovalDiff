# Implementation status

## Completed setup and Phase 1

- [x] Review the problem statement, project brief, and both versions of the plan before coding.
- [x] Move all four source documents into `docs/` and verify their contents with SHA-256 before and after the move.
- [x] Initialize Git on `main`, ignore environments, credentials, caches, and generated evidence.
- [x] Create a Python 3.12.16 virtual environment and record tested development dependency versions.
- [x] Store six synthetic approvals with independent reviewed promises and unchanged raw tool arguments.
- [x] Implement original, broken, and fixed adapters using old and new catalog fixtures.
- [x] Record simulated effects only in memory, with explicit holds for missing business data.
- [x] Add the basic comparator needed for the first-session regression test.
- [x] Add human-readable and JSON demonstration commands plus an expected example report.

## Phase 1 validation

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

## Completed Phase 2

- [x] Establish the fixed structure in `STRUCTURE.md` and repository rules in `AGENTS.md`; organize fixtures and tests accordingly.
- [x] Bind candidate, schema, complete snapshot and versioned input content to each run and manifest.
- [x] Check workload limits before constructing replay keys or executing simulations.
- [x] Execute all 48 two-component or 96 three-component replay keys with fresh proposal and version copies plus an append-only recorder.
- [x] Reconcile exact keys and multiplicity; reject absent, extra, duplicate, conflicting, stale, malformed, or failed rows.
- [x] Preserve attempted actions on simulator errors and prevent partial evidence from supplying a state table.
- [x] Compare complete event lists and retain field differences, business holds, unsafe IDs, and A/B failure classifications.
- [x] Block on unsafe endpoints; assess the exact selected order and retain a safer zero-hold recommendation separately.
- [x] Implement the independent carrier rule C and both forward and rollback preflight checks.
- [x] Save full JSON evidence atomically; implement exit codes 0/1/2 and prevent reports from overwriting inputs.
- [x] Record operator requirements for pinned batches, isolation, worker drain, version propagation, and held-request rechecks.

## Phase 2 validation

Verified on Windows with Python 3.12.16 and the unchanged pinned test dependencies:

```text
.\.venv\Scripts\python.exe -m pytest -q --tb=short
182 passed in 26.38s
```

- Both candidates produce exactly 48 valid keys. The broken candidate preserves all calls and has four wrong final outcomes; the fixed candidate has zero final mismatches.
- Failure bits match the independently recorded code-only, data-only, combined-only, either-alone, and clean patterns. Fixed-adapter `010` patterns remain explicit observations.
- The carrier integration produces all 96 results and the complete independent eight-state unsafe-ID table. Exactly A,B,C and A,C,B pass forward; B,C,A and C,B,A pass rollback.
- Fixed B,A blocks with exactly `approval-B-24` and `approval-S-06`; the A,B recommendation does not change that verdict. Fixed rollback B,A passes.
- Equal-count missing/duplicate evidence, conflicting duplicates, extra keys, changed content under the same version name, altered raw calls or promises, unsupported schemas, failed replays, and tampered manifests all prevent a rollout decision.
- Workload limits apply before manifest key allocation or simulation. Every replay has distinct input copies and its own recorder; scans run with socket creation blocked in an integration test.
- Duplicate actions, wrong reviewed fields, and writes on rejection remain visible. Exceptions after recording attempted actions preserve those actions and force exit 2.
- Incomplete reports preserve valid per-row differences while withholding summary conclusions and rollout routes.
- Atomic writes preserve an existing report if replacement fails, clean their temporary files, and return exit 2 when a full report cannot be saved. Default evidence saving and protection of input files are tested.
- Documentation links resolve, all Phase 1 regression tests still pass after file moves, and original source documents remain unchanged.

Reviewable local evidence was generated under `reports/`: `phase2-broken.json`, `phase2-catalog-first.json`, `phase2-carrier.json`, and `phase2-rollback.json`. These generated artifacts are intentionally ignored by Git.

## Next phase

Phase 3: add the independent seven-request challenge and an exhaustive rollout scorer in `approvaldiff/planner.py`, with an independent oracle under `tests/oracle.py`. Reproduce all six scores and return B,A,C holding exactly Q and R. A positive-hold recommendation must retain a blocked automatic gate.

The `demo` command remains a demonstration. `scan --gate` supplies an offline preflight for a selected order. Minimum positive-hold optimization, a real workflow engine, cloud integration, and benchmarks have not been implemented.
