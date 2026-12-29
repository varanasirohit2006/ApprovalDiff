# Fixed project structure

Keep these top-level responsibilities throughout the remaining phases. Add modules inside their assigned directories rather than moving the project again.

```text
ApprovalDiff/
  approvaldiff/
    __init__.py                 Package identity
    __main__.py                 Thin python -m entry point
    cli.py                      Arguments, command output and exit codes
    models.py                   Shipping records, versions and action recorder
    fixtures.py                 Strict input loading and default fixture location
    shipping.py                 Pure shipment simulation and carrier rules
    checker.py                  Independent promise-versus-effect comparison
    demo.py                     Phase 1 demonstration
    replay.py                   Run binding, manifests, isolation and reconciliation
    release.py                  Selected-order preflight and zero-hold reachability
    report.py                   Evidence serialization and atomic report writes
  fixtures/
    shipping/                   Approved snapshots, catalogs and carrier versions
    expected/
      shipping/                 Independent tables and regression report examples
  tests/
    conftest.py                 Shared fixture loading and test configuration
    unit/                       Model, input, simulator, checker and writer checks
    integration/                Replay coverage and release-policy behavior
    cli/                        Commands, JSON reports and exit-code checks
  docs/                         Original sources, plan, decisions and progress
  reports/                      Generated full scan evidence (ignored)
  tmp/                          Scratch files and pytest data (ignored)
  AGENTS.md                     Rules for future implementation work
  README.md                     Setup, commands and current capabilities
  pyproject.toml                Project metadata and pytest configuration
  requirements-dev.txt          Exact tested development dependency versions
  .python-version               Required interpreter series
```

## Rules for later phases

- Phase 3 adds `approvaldiff/planner.py`, the independent challenge fixture, and `tests/oracle.py`. Phase 4 extends the planner and compares it with that independent oracle. `release.py` currently checks zero-hold reachability; it does not minimize a positive number of holds.
- Phase 5 adds `approvaldiff/workflow.py` and workflow integration tests. Phase 6 adds `approvaldiff/renewals.py`, `fixtures/renewals/`, and `fixtures/expected/renewals/`.
- Add container, CI, and infrastructure files at their planned phase. Keep infrastructure definitions in `infra/` and CI workflows in `.github/workflows/` when needed.
- Runtime code must never import the expected fixtures or use them to calculate an observed result. Input fixtures are read-only during demonstrations and scans.
- Keep all generated evidence in `reports/`. Every scan saves a uniquely named full JSON report there by default; `--output` chooses a specific destination. Do not overwrite shipping inputs with reports.
- Preserve the supplied source documents under their original filenames in `docs/`. Record progress in `IMPLEMENTATION_STATUS.md` and decisions in review or design documents.
