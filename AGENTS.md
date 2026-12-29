# ApprovalDiff workspace conventions

Follow the fixed layout in `docs/STRUCTURE.md` for every implementation phase.

- Keep the application in the root `approvaldiff/` package. Keep `__main__.py` as a thin entry point.
- Keep reviewed inputs separate from observed effects and independent expected results.
- Put shipping inputs in `fixtures/shipping/` and independent shipping expectations in `fixtures/expected/shipping/`.
- Put focused tests in `tests/unit/`, cross-module behavior in `tests/integration/`, and command tests in `tests/cli/`.
- Keep all source documents and project documentation in `docs/`. Preserve the four supplied source documents.
- Write generated scan reports under `reports/` and scratch files under `tmp/`; both are ignored by Git.
- Add new domain modules and fixture directories only when their implementation phase starts.
- Run `.\.venv\Scripts\python.exe -m pytest -q` from the repository root after substantive changes.
- Keep the mandatory core offline and use synthetic data. Preserve attempted actions, including duplicate writes.
- Block release decisions on incomplete evidence, invalid inputs, or unsafe endpoints. A safer recommendation must not change the decision for the selected order.
