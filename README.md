# ApprovalDiff

ApprovalDiff checks whether a pending human approval still means the same thing after code or data changes. Phase 1 reproduces the shipping example: identical saved arguments approve one filter, but a broken adapter resolves the quantity to a case of twelve.

**Status: Phases 0 and 1 implemented.** The project currently provides an offline simulator, a basic promise comparator, synthetic fixtures, and a demonstration CLI. Phase 2 adds complete replay manifests and release decisions; Phases 3 and 4 add the rollout planner.

## Run locally

Run these PowerShell commands from the repository root. The workspace already has a Python 3.12 virtual environment at `.venv/`.

```powershell
.\.venv\Scripts\python.exe -m approvaldiff demo
.\.venv\Scripts\python.exe -m approvaldiff demo --candidate fixed
.\.venv\Scripts\python.exe -m approvaldiff demo --json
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

`demo` returns exit **0** when the demonstration completes, including the intentionally broken example. Invalid invocation or input returns **2**. This command does not make a release decision. The `scan`, `plan`, and `--gate` interfaces belong to later phases.

## Structure

```text
approvaldiff/            Frozen records, JSON loading, simulator, comparator, CLI
fixtures/               Synthetic approvals and both catalog versions
fixtures/expected/      Independent expected matrix and a sample JSON report
tests/                  Regression, negative-input, isolation, and CLI tests
docs/                   All four original documents plus review and progress
reports/                Generated evidence, ignored by Git
tmp/                    Temporary files and pytest scratch data, ignored by Git
```

The simulator produces immutable effect records in memory. The comparator checks action count, action type, order, SKU, destination, and piece count against the saved promise. It never looks up catalog data. Tuples keep in-memory evidence immutable; JSON represents them as arrays.

The expected quantities are transcribed independently in [shipping_matrix.json](fixtures/expected/shipping_matrix.json). A complete example of the observed demonstration is saved in [phase1-broken.json](fixtures/expected/phase1-broken.json). The application never reads either expected file.

## Documents and scope

Read the [plan review](docs/PLAN_REVIEW.md), [implementation status](docs/IMPLEMENTATION_STATUS.md), and [original implementation plan](docs/APPROVALDIFF_PLAN.md). The original problem statement and both PDFs are in `docs/` with their supplied filenames and contents preserved.

The supplied brief refers to a starter ZIP that was absent from the workspace. This implementation was written from the supplied requirements and tables. Real LangGraph checkpoints, exhaustive and exact planning, renewals, containers, CI, AWS, and performance measurements remain future work in the phase order of the implementation plan.
