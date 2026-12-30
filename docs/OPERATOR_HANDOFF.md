# Release-check handoff

The Phase 2 gate is an offline preflight over a pinned synthetic approval batch. A passing result applies to the exact candidate, input content, versions, direction, and selected order in its report. It does not control live workers.

1. Save the report before rollout. Record the run ID, snapshot ID, input digest, selected order, and full union of held approval IDs. A block or error stops automatic promotion.
2. Pin the approval batch. Pause new approvals or route them to another batch. If inputs, candidate versions, or observed worker versions drift, stop and rescan.
3. If a supervised rollout requires holds, isolate those requests first and verify that workers cannot process them. A planner recommendation alone cannot enforce isolation.
4. Apply one component change at a time. Verify active versions, worker drain, and catalog or carrier propagation at every boundary. The simulator assumes one stable version set per request, without mixed workers or rollout history.
5. Recheck held requests against the actual resulting versions before release. Retain unresolved requests and obtain a fresh decision when the reviewed promise cannot be honored. Record each recheck outcome.
6. For rollback, use `--direction rollback`; the order names components being restored. With the fixed two-component example, restore B (catalog), verify propagation, and then restore A (adapter). Restoring A first exposes S-06 and B-24.

Example preflight commands:

```powershell
.\.venv\Scripts\python.exe -m approvaldiff scan --candidate fixed --order A,B --gate --output reports/fixed-adapter-first.json
.\.venv\Scripts\python.exe -m approvaldiff scan --candidate fixed --order B,A --gate --output reports/fixed-catalog-first.json
.\.venv\Scripts\python.exe -m approvaldiff scan --candidate fixed --direction rollback --order B,A --gate --output reports/fixed-rollback.json
```

The first and third commands pass this synthetic preflight. The second blocks with `approval-B-24` and `approval-S-06`, while preserving A,B as a safer forward order. Worker barriers and live version verification remain operator responsibilities.

Phase 3 adds an exhaustive minimum-hold recommendation to scan reports. The selected order's verdict remains independent of that recommendation. When every order needs holds, the report keeps the best route and its IDs but still blocks automatic promotion. If search cannot complete within `--max-orders`, the report returns error 2 without any route. A standalone `plan --input` result is a solver demonstration without verified replay evidence and cannot authorize release.

Phase 4 defaults to exact search with held-set pruning. Use `--max-transitions`, `--max-labels`, and `--max-comparisons` to bound label extensions, retained histories, and subset checks. A stopped search records incomplete diagnostics and returns error 2 without a route, even if a promising candidate was found. `--max-orders` applies to `--solver exhaustive` and `--all-orders`; it is not a bound on exact graph search.
