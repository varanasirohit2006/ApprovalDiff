# Phase 4 local validation and measurements

The exact planner matches the independent recursive oracle and exhaustive solver on all 200 generated tables. It also finds the history-trap optimum B,A,C,D with one held ID, Q. These are synthetic correctness checks and local measurements, not production capacity estimates.

## Reproduce

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts/evaluate_planner.py --output reports/phase4-evaluation.json
.\.venv\Scripts\python.exe -m approvaldiff plan --input fixtures/planning/history-trap.json --gate
```

The history-trap command returns exit 1 because one hold requires human enforcement. Generated evidence lives in `reports/` and is ignored by Git. The evaluation JSON stores every input, seed, oracle outcome, returned route, raw measurement, search counters, and configuration. No failing seed was observed. The script saves a reproducible failing input under `reports/phase4-failing-case.json` if a later run disagrees; promote a reproduced failure to a permanent fixture before repairing it.

## Correctness coverage

Seed **40817** produces 40 tables for each component count from 2 through 6, with 1-20 request IDs, clean endpoints, and sparse, dense, or highly overlapping unsafe sets. Sparse and dense exposures include each request with probability 0.1 and 0.8 respectively. High-overlap cases share the first 75% of request IDs (at least one) across intermediate states and include remaining IDs with probability 0.2.

Every case checks equal minimum costs against both independent references, a valid permutation, exact held IDs for the returned route, and a deterministic exact rerun. Tests also reorder input components, states, and IDs and check deterministic output. Different tied routes between exact and exhaustive search are allowed.

Additional regressions cover the four-component history trap, an unequal-size incomparable-history trap, equal-set deduplication, strict-superset removal, three consecutive exposures of one request, rollback, unsafe endpoints, complete manifest validation, wrong actions, duplicate writes, and writes after rejection. Forced search stops produce incomplete diagnostics and no returned route, including a stop after a final-state candidate has already been discovered.

## Measurement method

Environment: CPython **3.12.16**, Windows 11 AMD64, Intel64 Family 6 Model 186 Stepping 2, 12 logical CPUs as reported by the local runtime. Detailed CPU model and physical memory queries were unavailable. The raw JSON records the platform string and executable.

Each input/method has **one measured run**, no warmup, using `time.perf_counter` with `tracemalloc` enabled. Memory is peak traced Python allocations during search, not process RSS. Validated input construction, independent oracle calculation, and the deterministic rerun are outside measured intervals. Results below are the minimum and maximum observations across 40 different tables per row, not repeated-trial confidence intervals or latency percentiles.

| Components | Exact elapsed ms | Exhaustive elapsed ms | Exact peak bytes | Exhaustive peak bytes |
| ---: | ---: | ---: | ---: | ---: |
| 2 | 0.768-1.334 | 0.229-0.804 | 8,808-17,120 | 3,616-8,816 |
| 3 | 1.420-2.821 | 0.654-1.706 | 14,592-32,304 | 5,528-14,104 |
| 4 | 2.780-8.768 | 2.253-5.178 | 25,496-68,872 | 10,096-27,120 |
| 5 | 8.121-29.441 | 17.894-24.172 | 49,240-133,208 | 19,000-54,224 |
| 6 | 17.925-137.987 | 125.298-200.506 | 96,660-369,684 | 35,276-107,172 |

Exact search has additional overhead on small tables and retains more history data. Larger sampled cases show the value of pruning, but overlapping timing ranges are not a claim that it wins on every input. These measurements do not isolate the share of time spent in set unions, so there is no measured basis for adopting integer bit masks now. The implementation keeps ordinary `frozenset` records.

Across the 200 exact runs, observed maxima were **91 labels at one state**, **551 total retained labels**, **930 label extensions**, and **23,580 subset comparisons**. The largest seeded case has 64 states and 192 graph edges; multiple labels can traverse the same edge.

## Completed range and stopping boundaries

Separate all-clean tables probe the state-space bound. Every state keeps one held set; this is a favorable case and does not represent dense or incomparable frontiers.

| Components | States | Graph edges / label extensions | Elapsed | Peak Python bytes |
| ---: | ---: | ---: | ---: | ---: |
| 7 | 128 | 448 | 44.995 ms | 203,196 |
| 9 | 512 | 2,304 | 244.792 ms | 912,224 |
| 12 | 4,096 | 24,576 | 2.666 s | 8,321,728 |

The largest completed probe is therefore **12 components on an all-clean input**, at the configured 4,096-state bound. The general case can still grow exponentially in both states and incomparable held sets.

Default limits are 1,000,000 label extensions (`--max-transitions`), 100,000 retained labels, and 5,000,000 subset comparisons. Exact search checks these during execution. Its `state_transitions` counter counts graph edges; the extension budget counts the possibly larger number of label extensions along those edges. Counters never establish completion by themselves; a successful full search and trace verification are required.

The forced exact limit of one extension returned incomplete/error with no optimum. A clean nine-component exhaustive run stopped before enumeration because 362,880 orders exceed the default 40,320-order budget. `--all-orders` remains a separately bounded exhaustive audit even when the selected solver is exact. Input validation rejects more than 4,096 states before constructing the expected subset space.

The broader repeated-trial benchmarks, timing distributions, and workflow/cloud measurements remain Phase 8 work.
