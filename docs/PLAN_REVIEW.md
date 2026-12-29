# Plan review before implementation

The implementation plan is sufficient to start Phase 1. It covers the functional requirements in the problem statement and the worked examples in the project brief. No missing requirement prevents the local shipping experiment.

## Source comparison

| Requirement or example | Plan coverage | Implementation timing |
| --- | --- | --- |
| Preserve what the reviewer saw separately from the unchanged call | Phase 0 and Phase 5 | Frozen synthetic records now; real checkpoints in Phase 5 |
| Original, broken, and fixed unit interpretation | Phase 1 | Implemented in Phase 1 |
| Six orders and all 24 approved quantities in brief page 5 | Phase 1 table and exit test | Independent fixture and regression tests in Phase 1 |
| Reject means no action; missing business data means hold | Phase 1 exit test and Phase 2 classifications | Simulator and basic comparator now |
| Check every code/data combination and both decisions | Phase 2 | Demo exercises the combinations now; manifest reconciliation remains Phase 2 |
| Refuse planning with incomplete evidence or unsafe endpoints | Phases 2-4 | Remains required before any planner can run |
| Minimum distinct held requests and the greedy counterexample | Phase 3 | Deferred to Phase 3 |
| Preserve identities, prune supersets, verify against an oracle | Phase 4 | Deferred to Phase 4 |
| Real pause/resume and immutable reviewed proposals | Phase 5 | Deferred to Phase 5 |
| Subscription renewal domain | Phase 6 | Deferred to Phase 6 |
| Release gate, isolation, container and AWS failure handling | Phase 7 | Deferred to Phase 7 |
| Measurements, failure recovery and claims tied to evidence | Phases 8-9 | Deferred until the relevant implementation exists |

Reviewed sources: [problem statement](ApprovalDiff_Problem_Statement.docx), [project brief](ApprovalDiff-project-brief.pdf), [PDF plan](ApprovalDiff-Project-Plan.pdf), and [Markdown plan](APPROVALDIFF_PLAN.md). The Phase 0-1 rules and table in PDF plan page 3 agree with the Markdown plan and brief page 5. The six rollout scores in brief page 6 agree with Phase 3 of the plan.

## Decisions that make Phase 1 concrete

1. **Missing starter:** the referenced starter ZIP and its code/tests are absent. Rebuild the synthetic example from the supplied table. No prior prototype test result counts as validation of this implementation.
2. **Source of truth:** retain all original documents unchanged. Follow the more detailed implementation plan's phase order; use the brief's table as the independent outcome oracle. A separate status file tracks implementation.
3. **Interpreter:** use Python 3.12.16 from the bundled runtime to create `.venv/`. Pin the exact test dependencies actually used. There are no application dependencies.
4. **Record contract:** use schema version 1, stable approval and checkpoint IDs, workflow type `shipping`, and a separate versioned promise. Frozen records and nested tuples prevent mutation. An omitted raw unit remains omitted on serialization.
5. **Evidence contract:** a simulation returns an ordered tuple of effects, or an explicit hold reason with zero effects. Rejection returns zero effects before catalog lookup. Missing SKUs or unavailable selected units are business holds. Malformed records, unsupported versions, and invalid decisions are errors.
6. **Fixed quantity:** the fixed adapter requests the promise's reviewed piece count in `piece` units. It preserves the saved raw call as evidence. This also preserves the review when a future raw call explicitly specifies cases. Order, SKU, and destination still come from the raw call, and the independent comparator checks them against the promise.
7. **Explicit units:** original and broken adapters honor a supplied raw unit; their default and fast-shipping rules apply when the unit is omitted. All six source examples omit it. An unavailable unit always holds without fallback.
8. **Early comparator:** implement only single-result comparison now to support the first-session regression test in the plan. Full replay coverage, classifications, endpoint validation, and release policies remain Phase 2 work.
9. **Early CLI:** provide `demo --candidate broken|fixed [--json]`. A successful demo exits 0 even when demonstrating the defect. It is not a release gate. Invalid input exits 2. Do not expose unfinished scan or planner commands.
10. **Fixture choices:** SOLO and PAIR use case size 1. Old defaults are pieces for every item. New defaults change only S-06 and B-24 to cases. F-12 and B-24 always support fast shipping; K-08 gains it in the new catalog. Both units are available in the baseline fixtures; negative tests remove them.

## Remaining requirements

The plan is a roadmap, not evidence that future phases work. Phase 2 must add exact result-key reconciliation, resource limits, run identity, and safe endpoint checks before any release recommendation is trusted. Worker drain and data propagation are operator requirements for later integration. AWS account, network, spending, and cleanup details are deliberately left to Phase 7 and do not block Phase 1.
