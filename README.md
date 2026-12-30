# ApprovalDiff

ApprovalDiff checks whether a pending human approval still means the same thing after code or data changes. Phase 1 reproduces the shipping example: identical saved arguments approve one filter, but a broken adapter resolves the quantity to a case of twelve.

**Status: Phases 0-3 implemented.** The project provides offline simulation, exact replay coverage checks, promise comparisons, and an exhaustive planner that minimizes distinct held requests. Phase 4 adds search pruning for larger cases.

## Run locally

Run these PowerShell commands from the repository root. The workspace already has a Python 3.12 virtual environment at `.venv/`.

```powershell
.\.venv\Scripts\python.exe -m approvaldiff demo
.\.venv\Scripts\python.exe -m approvaldiff demo --candidate fixed
.\.venv\Scripts\python.exe -m approvaldiff demo --json
.\.venv\Scripts\python.exe -m approvaldiff scan --candidate fixed --order A,B --gate
.\.venv\Scripts\python.exe -m approvaldiff scan --candidate fixed --with-carrier --order A,C,B --gate
.\.venv\Scripts\python.exe -m approvaldiff plan --input fixtures/challenge.json --all-orders --gate
.\.venv\Scripts\python.exe -m pytest -q
```

The application uses only the Python standard library. It needs no account, model key, cloud service, or network access to run. Tests use pytest.

To recreate the environment on another machine with Python 3.12 installed:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

On macOS or Linux, create the environment with `python3.12 -m venv .venv` and use `.venv/bin/python` in place of the Windows interpreter path. Dependency versions are recorded in [requirements-dev.txt](requirements-dev.txt).

## Expected demonstration

The default command reproduces the brief's broken-candidate matrix, with quantities expressed in individual pieces:

| SKU | Original | Code only | Data only | Both |
| --- | ---: | ---: | ---: | ---: |
| SOLO | 1 | 1 | 1 | 1 |
| F-12 | 1 | 12 | 1 | 12 |
| S-06 | 2 | 2 | 12 | 12 |
| K-08 | 1 | 1 | 1 | 8 |
| B-24 | 1 | 24 | 24 | 24 |
| PAIR | 2 | 2 | 2 | 2 |

All four states use the same saved arguments. The fixed adapter requests the reviewed quantity explicitly in pieces. It produces zero final mismatches. The data-only state still exposes S-06 and B-24 because it runs the original adapter against the new catalog.

Every rejection produces no action. Missing SKUs and unavailable units hold an approved request with a reason and no effects. Invalid inputs raise an error rather than becoming holds.

`demo` returns exit **0** when the demonstration completes, including the intentionally broken example. Invalid invocation or input returns **2**. Use `scan --gate` for a release preflight decision.

## Phase 2 replay and release checks

Every two-component scan runs 6 requests across 4 version states and both decisions, producing exactly **48** results per candidate. Adding the carrier runs all 8 states for **96** results. A is the adapter, B is the catalog, and C is the independent carrier rule. New C interprets a missing unit as a case for F-12; fixed A explicitly requests pieces.

```powershell
.\.venv\Scripts\python.exe -m approvaldiff scan --candidate broken --gate --output reports/broken.json
.\.venv\Scripts\python.exe -m approvaldiff scan --candidate fixed --order B,A --gate --output reports/catalog-first.json
.\.venv\Scripts\python.exe -m approvaldiff scan --candidate fixed --order A,B --gate --output reports/adapter-first.json
.\.venv\Scripts\python.exe -m approvaldiff scan --candidate fixed --direction rollback --order B,A --gate
```

| Case | Expected result with `--gate` |
| --- | --- |
| Broken candidate | Exit 1: unsafe final state, no rollout route |
| Fixed B,A | Exit 1: hold B-24 and S-06; recommend A,B without changing the selected-order verdict |
| Fixed A,B | Exit 0: complete evidence, clean endpoints, and zero intermediate holds |
| Fixed rollback B,A | Exit 0: restore catalog before old adapter |
| Missing, corrupt, duplicate, conflicting, or stale evidence | Exit 2: error, no rollout route |

All scans save their full JSON evidence atomically under `reports/` by default. Use `--output` for a specific filename and `--json` to print the same report. A failed report write returns exit 2. Both scan and plan commands protect the repository `fixtures/` tree; custom shipping input directories and the exact planning input file are also protected. Running `scan` without `--gate` is inspection mode: a completed scan exits 0 while retaining its pass/block verdict in the report; errors still exit 2.

Each run binds the snapshot, schema, candidate, catalogs, and optional carriers to its manifest. Replays use fresh copies and append-only action recorders. Exact result keys and their multiplicity must match the manifest; equal counts alone are insufficient. Exceptions preserve any recorded attempted actions and block the run. Unknown inputs are errors, while known missing SKUs or units are business holds.

The report retains field differences and reasons, classifies A/B failure patterns, lists all unsafe state IDs, and records the selected path, newly held IDs, and their distinct union. The Phase 3 planner evaluates every rollout order and recommends the minimum number of distinct held IDs, retaining alphabetical order for ties. The gate evaluates the exact requested order. A recommendation with positive holds remains blocked. A configured search limit returns an error without a partial recommendation.

The gate is an offline preflight for the exact selected order. See [operator handoff](docs/OPERATOR_HANDOFF.md) for snapshot pinning, request isolation, worker drain, propagation checks, rollback, and rechecks.

## Phase 3 exhaustive planner

The independent [challenge](fixtures/challenge.json) contains seven request IDs and all eight A/B/C states. It is a solver test separate from the six shipping approvals.

```powershell
.\.venv\Scripts\python.exe -m approvaldiff plan --input fixtures/challenge.json --all-orders --gate --output reports/phase3-challenge.json
.\.venv\Scripts\python.exe -m approvaldiff plan --input fixtures/challenge.json --order A,B,C --json
```

| Order | Distinct held IDs | Cost |
| --- | --- | ---: |
| A,B,C | P, Q, R | 3 |
| A,C,B | P, S, T | 3 |
| B,A,C | Q, R | **2** |
| B,C,A | Q, R, T, U, V | 5 |
| C,A,B | S, T, U, V | 4 |
| C,B,A | T, U, V | 3 |

Greedy starts with A because one immediate hold looks cheaper than two. Exhaustive scoring chooses B,A,C: Q and R appear at both B and AB, but each ID counts once. Each step retains both the full exposure set and newly held IDs.

`plan` always labels the input as a standalone unsafe table with unverified replay evidence. With `--gate`, a valid puzzle result returns exit 1, including a zero-hold puzzle. Missing/duplicate states, unknown IDs, malformed input, an exceeded search budget, or a failed report write return exit 2. Unsafe endpoints block with exit 1 and no route. Without `--gate`, successful inspection returns 0 while retaining the blocked verdict in the report. Only `scan --gate` can pass an offline release preflight after verified replays.

The planner validates every subset before scoring, keeps all request identities, enumerates permutations of sorted components, and rechecks the winning trace. `--all-orders` retains each scored route; the default keeps only the best route and the greedy comparison. Both commands support `--max-orders` (default 40,320, or 8! orders). The table validator caps the state space at 4,096 states; actual exhaustive planning usually reaches its factorial budget first. `--direction rollback` scores component removal orders.

The implementation uses ordinary sets and `itertools.permutations`. Its work grows as k! orders with k steps and set unions proportional to affected IDs. These are configured limits, not performance claims. A separate recursive [test oracle](tests/oracle.py) imports no application code. Independent expected scores are in [the planning expectations](fixtures/expected/planning/challenge.json). Phase 4 will introduce pruning while preserving this exhaustive baseline.

## Structure

```text
approvaldiff/            Models, simulation, replay, exhaustive planning, release policy, CLI
fixtures/challenge.json Independent complete planning challenge
fixtures/shipping/      Synthetic approvals, catalogs and carrier versions
fixtures/expected/shipping/  Independent matrices, contracts and sample evidence
fixtures/expected/planning/  Handwritten rollout scores and optimum
tests/oracle.py          Independent recursive planner reference
tests/unit/             Focused validation and pure function tests
tests/integration/      Replay reconciliation and release behavior
tests/cli/              Commands, JSON output and exit codes
docs/                   All four original documents plus review and progress
reports/                Generated evidence, ignored by Git
tmp/                    Temporary files and pytest scratch data, ignored by Git
```

The simulator produces immutable effect records in memory. The comparator checks action count, action type, order, SKU, destination, and piece count against the saved promise. It never looks up catalog data. Tuples keep in-memory evidence immutable; JSON represents them as arrays.

The expected quantities are transcribed independently in [matrix.json](fixtures/expected/shipping/matrix.json). A complete Phase 1 example is saved in [phase1-broken.json](fixtures/expected/shipping/phase1-broken.json), and Phase 2 expectations are in [phase2-contract.json](fixtures/expected/shipping/phase2-contract.json). Application code never reads expected fixtures. Follow the [fixed structure](docs/STRUCTURE.md) and repository [agent conventions](AGENTS.md) as later phases add modules.

## Documents and scope

Read the [plan review](docs/PLAN_REVIEW.md), [implementation status](docs/IMPLEMENTATION_STATUS.md), and [original implementation plan](docs/APPROVALDIFF_PLAN.md). The original problem statement and both PDFs are in `docs/` with their supplied filenames and contents preserved.

The supplied brief refers to a starter ZIP that was absent from the workspace. This implementation was written from the supplied requirements and tables. Search pruning, real LangGraph checkpoints, renewals, containers, CI, AWS, and performance measurements remain future work in the phase order of the implementation plan.
