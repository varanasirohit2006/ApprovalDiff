# ApprovalDiff project plan

*Six weeks  /  One developer*

A manager approves one filter. While the request waits, a catalog or code change turns one piece into a case of twelve. Build a checker that shows what would ship, then find the rollout that interrupts the fewest pending requests.

> **First milestone** — By the end of week 3, demonstrate the failure, the repair and the optimal three-component rollout from a terminal. The local demo needs no account, model key or external service.

[Weekly checklist and first 90 minutes](#section-16) · [Design](#section-2) · [Interview walkthrough](#section-14)

### Build order and time budget

| Phase | Work | Hours | Proof of completion |
| --- | --- | --- | --- |
| [0](#section-3) | Set up the experiment | 3 | One synthetic approval and a passing smoke test. |
| [1](#section-3) | Simulate shipments | 7 | An unchanged call produces 1 or 12 pieces. |
| [2](#section-4) | Check every outcome | 10 | Two 48-replay scans explain the bug and repair. |
| [3](#section-6) | Score every order | 8 | All six orders agree with the brief. |
| [4](#section-7) | Find the exact minimum | 12 | The exact planner agrees with exhaustive search on small cases. |
| [5](#section-9) | Resume paused workflows | 10 | A saved proposal survives a version change. |
| [6](#section-10) | Check renewals | 6 | The same checker catches a change in billing terms. |
| [7](#section-11) | Run a release check in CI | 14 | A container and a single AWS task stop unsafe runs. |
| [8](#section-13) | Measure and present | 12 | Reproducible results, limits and a one-minute demo. |
| [9](#section-15) | Scale if needed | +12–20 | A retried job leaves one committed result. |

### What counts as a finished project

**Local core, 40 hours.** Phases 0–4 deliver an offline checker and an exact planner. Include a minimal command line and tests from the start. Use the phase links above to jump to the build steps.

**Workflow demo, 56 hours total.** Phases 5–6 add real pause and resume behavior plus a second business domain. A model-assisted proposal is a separate experiment with a deterministic fallback.

**Full target, 84 hours budgeted.** Phases 7–8 take the estimate to 82 hours. Reserve two hours for integration. Week 5 assumes AWS access and a test network. Extend the schedule if setup takes longer. Phase 9 has a separate budget.

The estimates assume 14 focused hours a week. All example numbers are expected results or test targets until the project reproduces them.

---

<a id="section-2"></a>

## Design — One program with a small core

*Applies to every phase*

Keep one Python package and one command line. The core reads plain data, produces a list of simulated actions and compares that list with a saved promise. An interviewer should be able to follow a single request without opening a cloud console.

### Follow one request

```text
Read-only lookup -> reviewed proposal -> paused snapshot
                                              |
                       candidate versions + decision
                                              v
Isolated simulator -> list of effects -> compare with promise
                                              |
                      verified results for every version set
                                              v
                       planner -> report -> CI decision
```

### Add files only as the corresponding phase starts

| File in approvaldiff/ | Small public interface | Responsibility |
| --- | --- | --- |
| `models.py` | Proposal, Effect, Result | Frozen records for inputs and explicit evidence for each replay. |
| `shipping.py` | `simulate(proposal, versions)` | Resolve units and record simulated actions. No network client. |
| `checker.py` | `compare(promise, decision, effects)` | Compare count, action type and reviewed fields. No catalog lookup. |
| `replay.py` | `scan(snapshot, candidate)` | Build expected keys, run both decisions and validate coverage. |
| `planner.py` | `score(order, unsafe)` and `solve(unsafe)` | Work only with component sets and request IDs. |
| `__main__.py` | `scan` and `plan` commands | Parse options, write one report and return its exit code. |
| `workflow.py`, `renewals.py` | Pause, resume, simulate renewal | Add in weeks 3–4. Reuse the checker and planner. |

### Keep the coding style explainable

Use dataclasses, lists, dictionaries, ordinary loops, `frozenset`, `itertools`, `argparse` and JSON. Keep the exhaustive reference in `tests/oracle.py`. Add `report.py` only when formatting distracts from input handling. Separate `fixtures/`, `tests/` and generated `reports/`.

> **Design rule** — A new workflow supplies a proposal, simulator and reviewed fields. If adding renewals changes the search algorithm, move business logic out of the planner.

---

<a id="section-3"></a>

## Phases 0–1 — Reproduce the one-filter failure

*Week 1  /  10 hours*

Start with a single failing test. The reviewer sees order DEMO-F-12, item F-12, destination Home-A and one piece. The saved tool call has quantity 1 and omits the unit. Both facts must survive replay.

### Phase 0  /  Set up a repeatable experiment

- [ ] Create a Git repository if needed, a Python 3.12 virtual environment and a small package with tests. Start with `pytest` as the only development dependency. Record the interpreter and lock the versions actually tested.
- [ ] Exclude the environment, credentials, caches and generated reports from commits. Commit sanitized fixtures and one expected report. Use synthetic data exclusively.
- [ ] Save the raw tool arguments separately from the versioned promise. Give each pending approval a stable ID, checkpoint ID and workflow type. Map one approval to one paused checkpoint for this exercise.

### Phase 1  /  Implement three small shipping rules

**Original adapter.** Follow the catalog default. In the old catalog every SKU defaults to pieces. In the new catalog only S-06 and B-24 default to cases. Multiply the requested quantity by the case size only for a case order.

**Broken adapter.** Prefer cases when fast shipping is enabled. Otherwise follow the catalog. F-12 and B-24 have fast shipping in both catalogs. K-08 gains it only in the new catalog. Other items never have it.

**Fixed adapter.** Explicitly request individual pieces. If the unit is unavailable, return a hold with a reason. Never silently convert the promise to a different unit.

| SKU | Qty | Case size | Original | Code only | Data only | Both |
| --- | --- | --- | --- | --- | --- | --- |
| SOLO | 1 | 1 | 1 | 1 | 1 | 1 |
| F-12 | 1 | 12 | 1 | 12 | 1 | 12 |
| S-06 | 2 | 6 | 2 | 2 | 12 | 12 |
| K-08 | 1 | 8 | 1 | 1 | 1 | 8 |
| B-24 | 1 | 24 | 1 | 24 | 24 | 24 |
| PAIR | 2 | 1 | 2 | 2 | 2 | 2 |

The PDF supplies the expected piece counts. Each SKU labels one request. Control case sizes and fast-shipping flags are fixture choices. Keep the expected table independent of the simulator.

> **Exit test** — Show unchanged arguments, then show one versus twelve pieces. All 24 approved outcomes must match the table. A rejected request produces an empty list.

---

<a id="section-4"></a>

## Phase 2  /  Replay — Check the promise on every replay

*Weeks 1–2  /  10 hours total*

Run two separate scans, one for the broken adapter and one for the fix. Freeze the original proposal before each scan. An isolated replay can only append events to an in-memory recorder.

### Build the expected work before executing it

1. Bind versions, schema and snapshot to a run ID. Validate decisions, quantities, IDs and promises. Check the expected workload against a configured limit before allocating it.
2. For every checkpoint, enumerate every old/new combination and both decisions. Use a canonical sorted component key so BA and AB refer to the same state.
3. For each key, start with a fresh copy and an empty recorder. Run the decision path, collect every attempted action and compare the full list with the saved review. Retain the observed values and the reason for any difference.
4. Compare actual keys with the expected manifest, including multiplicity. Reject absent, extra, conflicting or duplicate result rows. Equal row counts alone prove nothing.

```text
result key = (run_id, checkpoint_id, version_set, decision)
expected replays = requests x 2^components x 2 decisions
6 x 4 x 2 = 48 per candidate     6 x 8 x 2 = 96 with a third component
```

### Distinguish an observed problem from missing evidence

| Observation | How to classify it | Consequence |
| --- | --- | --- |
| Approve | Exactly one expected action matching order, SKU, destination and pieces. | Match or mismatch with a field-level diff. |
| Reject | The complete event list must be empty. Even one attempted write fails. | Match or mismatch. |
| Missing business data | A completed replay records a missing SKU or unavailable unit and no action. | Hold that request. Require fresh review if the promise cannot be honored. |
| Incomplete evidence | No result, corrupt input, timeout, unrecoverable error or unknown version. | Block the run. Do not return a plan. |

### Turn replays into planner input

Collect the IDs that mismatch or require a hold on either decision. Count an ID once per state and retain all reasons. Any unsafe ID at either endpoint prevents planning. Known intermediate holds count toward route cost.

For each clean baseline, record failure bits in the order code only, data only, both. Label `101` code, `011` data, `001` combined only, `111` either alone and `000` clean. Preserve other patterns as observed. For example, `010` describes a data fault repaired by new code.

> **Exit test** — The broken scan finds 0 of 6 changed calls and 4 of 6 wrong final quantities. K-08 fails only when both changes are active. The fixed scan has zero final mismatches.

---

<a id="section-5"></a>

## Phase 2  /  Release policy — Turn findings into a release decision

*Week 2  /  Part of phase 2*

A planner can recommend which requests to isolate. It cannot prevent a live worker from processing them. For this project, only an order requiring zero holds can pass the automatic release check.

### Test the repair in both directions

| Order | Intermediate exposure | Decision with the fixed adapter |
| --- | --- | --- |
| Adapter then catalog | New code explicitly asks for pieces against the old catalog. | Pass after old workers have drained and the active version is verified. |
| Catalog then adapter | Old workers treat S-06 and B-24 as cases. | Block the selected order. Report the two IDs and the safer order. |
| Rollback from both | Restoring old workers first would expose the new defaults. | Restore the old catalog, confirm propagation, then restore the old adapter. |

### Add a genuine third component

Use a separate synthetic carrier rule C. For F-12 only, the new carrier treats a missing unit as a case even when the catalog defaults to pieces. The fixed adapter A supplies a unit, so the carrier honors it. B is the new catalog. This is an additional integration test designed for this project.

| State | Expected unsafe IDs | What explains the outcome |
| --- | --- | --- |
| Empty, A, AB, AC, ABC | None | The baseline is safe. Updated A prevents both ambiguous conversions. |
| B | S-06, B-24 | New catalog defaults meet old workers. |
| C | F-12 | New carrier fallback meets the old adapter. |
| BC | F-12, S-06, B-24 | Both rules apply before the adapter is repaired. |

### Define the operator handoff

- [ ] Before starting, record the chosen order and union of held IDs. If any are required, stop automatic promotion. An operator must isolate them and verify isolation before a supervised rollout.
- [ ] Pin the approval snapshot. Pause new approvals or route them to a separate batch. If the candidate, inputs or observed worker versions drift, stop and rescan.
- [ ] Apply one change at a time. Verify worker drain and data propagation at each boundary. For rollback, check the return path against the same evidence and recheck any changed inputs.
- [ ] Replay held requests again before release. Keep unresolved requests isolated and obtain a fresh decision if reviewed terms changed. Record the outcome of each recheck.

> **Exit test** — Generate all 96 results from the simulator. Exactly the two A-first orders need zero holds. The independent seven-request challenge in phase 3 has a different optimum.

---

<a id="section-6"></a>

## Phase 3 — Score every possible rollout first

*Week 2  /  8 hours*

Write the simplest correct solver before optimizing. The input is a complete table of unsafe request IDs for each active component set. The output is an order, its intermediate states, the union of held IDs and the size of that union.

### Reconstruct the independent challenge from the brief

A is the shipping adapter, B the catalog and C the carrier rules. The challenge has seven request IDs, P through V. Both the empty state and ABC have empty unsafe sets. Each step activates exactly one component.

| Order | First state and IDs | Second state and IDs | Distinct holds |
| --- | --- | --- | --- |
| A → B → C | A · P | AB · Q, R | 3 |
| A → C → B | A · P | AC · S, T | 3 |
| B → A → C | B · Q, R | AB · Q, R | **2, minimum** |
| B → C → A | B · Q, R | BC · T, U, V | 5 |
| C → A → B | C · T, U, V | AC · S, T | 4 |
| C → B → A | C · T, U, V | BC · T, U, V | 3 |

### Reference algorithm in plain language

```text
Validate all states and both endpoints first.
For each permutation of the sorted components:
    Start with empty active and held sets.
    For each component in the order:
        Add it to active. Union unsafe[active] into held.
    Remember the order if it has fewer distinct held IDs.
Return one minimum order, its held IDs and the step-by-step trace.
```

A greedy baseline picks the next component adding the fewest new held IDs, breaking ties alphabetically. Here it chooses A first because one looks cheaper than two. Both A-first paths cost three. B then A encounters Q and R twice and holds only two distinct requests.

### Keep the reference easy to trust

Use `itertools.permutations` and ordinary sets. Evaluate orders one at a time. For k components and n requests, there are k! orders with k steps each. Straightforward unions can cost O(n) per step, plus the cost of constructing state keys. Keep the exhaustive version for small inputs.

> **Exit test** — Reproduce all six scores. B → A → C holds exactly Q and R. Return this recommendation with a blocked automatic gate because two holds still need human enforcement.

---

<a id="section-7"></a>

## Phase 4  /  Search — Keep the identities of held requests

*Week 3  /  12 hours total*

At a given deployment state, two paths can have the same cost and a different future. Retain the sets that could still lead to a better answer. Start with ordinary immutable sets, which make the correctness argument visible in the code.

### A four-component test that catches the wrong shortcut

Use four components A, B, C and D. Set unsafe(A) = {P}, unsafe(B) = {Q}, unsafe(AB) = {}, and unsafe(ABC) = {Q}. All other nonempty, nonfinal states hold {X, Y, Z}. Both endpoints are safe.

| Prefix reaching AB | Already held | After adding C, then D |
| --- | --- | --- |
| A → B | P | P and Q, two distinct holds. |
| B → A | Q | Q only, one distinct hold. |

A single number at AB cannot distinguish these paths. Keeping the first equal-cost path can lose the optimal answer. A smaller count is also insufficient when the underlying IDs differ.

### Build the exact search one layer at a time

1. Use a `frozenset` of active components as a dictionary key. Each entry keeps several pairs of held IDs and the order that reached them. Start with one empty pair at the empty state.
2. Process states in order of increasing number of active components. Extend each retained pair by each remaining component in sorted order. Union the new state's unsafe IDs with the current held IDs.
3. At that same destination, discard a candidate if an existing held set is a subset of it. Otherwise remove strict supersets of the candidate and keep the new pair. For equal sets retain the first representative.
4. At the full state choose the smallest held set. Recompute its entire trace from the original table and verify the returned IDs. Guarantee one reproducible optimum. Do not promise all ties.

### Why pruning is safe

If H is a subset of J, then H union F is a subset of J union F for every future set F. Both paths at the same state have exactly the same available continuations. Dropping J cannot eliminate a strictly better cost. This assumes state depends only on active versions, with no rollout history or mixed workers.

### Explain the cost honestly

With three components, eight version sets connect through twelve one-component changes. In general there are k × 2^(k−1) such transitions. Each transition can carry multiple held sets, and each new set may need several subset comparisons. Track those counts when explaining runtime.

> **Optimization boundary** — There are 2^k component states. Each can retain many incomparable held sets. The search can still grow exponentially. Only switch to integer bit masks if measurements show that set operations dominate. Keep the readable oracle.

---

<a id="section-8"></a>

## Phase 4  /  Verification — Prove the planner on small inputs

*Week 3  /  Part of phase 4*

Use independent checks. The reference solver should enumerate orders without calling the optimized search or its pruning helpers. Verify each returned order directly against the input table before trusting its score.

### Commit these regression cases

| Test | Input or change | Required observation |
| --- | --- | --- |
| Clean and tied | All subsets are safe. Shuffle input order. | Cost zero and the same valid representative on every run. |
| Persistent exposure | One ID fails at three consecutive intermediate steps. | One hold, with all three reasons retained. |
| Distinct histories | Use the four-component example. | B → A → C → D wins with one hold. |
| Partial evidence | Drop an off-path result. Replace it with a duplicate from another key. | Reject even though the total count is unchanged. |
| Unsafe endpoint | Add one failure to the empty or full state. | No order. Identify the offending endpoint and ID. |
| Wrong action | Change destination, order or SKU. Add a second action or write on rejection. | Each violation is visible with the offending field or count. |
| Resource limit | Force the search to stop before it proves optimality. | Report an incomplete search and block. Never label a partial result optimal. |

### Run a seeded comparison

- [ ] Generate 40 tables for each k from 2 through 6, for 200 small cases. Use a recorded seed, 1–20 request IDs, and a mix of sparse, dense and highly overlapping unsafe sets. Keep endpoints clean for these tests.
- [ ] Check equal minimum costs, valid permutations, exact held IDs for the returned route and deterministic reruns. Different optimal routes can be equally correct. Save any failing seed and its table as a permanent fixture.
- [ ] Add invalid cases separately. Reject an omitted subset, extra component, unknown request ID or partial decision pair. Run these checks before search, including on states the winning path would skip.

### Decide whether optimization earned its place

Measure elapsed time, peak memory, number of states and maximum retained sets per state. If bit masks are justified, assign stable bit positions to sorted request IDs, replace union with bitwise OR and count with `bit_count()`. Repeat the same 200 cases before adopting the change.

> **Local milestone** — The demo is ready when the six-order table, the 96-replay integration case, the four-component trap and the seeded comparison pass offline. Publish the measured range, including where the search stops.

---

<a id="section-9"></a>

## Phase 5 — Replay a real approval pause

*Weeks 3–4  /  10 hours*

Introduce LangGraph after the pure functions work. The graph should answer one interview question clearly. What happens when a request pauses under the original code and resumes after a change?

### Build a small workflow

```text
lookup -> propose -> missing detail? -> ask for clarification and stop
                         |
                   complete proposal
                         v
                  review interrupt -> reject -> end
                         |
                      approve -> simulate -> end
```

1. Start with a deterministic read-only lookup over the synthetic orders. Validate order identity, SKU, destination and quantity before pausing. Show the reviewer the explicit piece count. Save the immutable proposal, raw arguments and schema version.
2. Use an in-memory checkpointer and a unique thread per test. Put the interrupt in a dedicated review node. Save the proposal in the previous node. Keep everything before the interrupt safe to repeat because the node restarts on resume.
3. For each replay key, recreate an isolated pause from the frozen proposal under the baseline graph in a fresh test store. Verify the saved review matches the original. Resume using the compatible candidate graph, same test store and thread ID, with the selected decision and pinned versions.
4. Keep node names and state fields compatible. The effect node reads the chosen simulation rules only after approval. Never regenerate the proposal during replay. Fail on an incompatible checkpoint or unexplained schema change.

### Verify the boundary

| Experiment | Expected behavior | Evidence to keep |
| --- | --- | --- |
| Resume twice on separate copies | Approve records one event. Reject records none. | Original snapshot unchanged. No shared recorder. |
| Swap candidate after pause | F-12 changes from one to twelve on the broken path. | Equal input and review fields, different effects. |
| Remove a required field | Clarify before approval or block an unreadable saved record. | No write and a precise reason. |

### Optional model-assisted proposal

A LangChain agent may use only the synthetic lookup tool. Validate its structured output or ask for clarification. Test on held-out prompts. Keep model calls out of the checker, solver and mandatory CI suite. A handcrafted proposal cannot demonstrate model accuracy.

> **Exit test** — Compare the graph-backed 48 results with the pure simulator for each candidate. Repeat in reverse decision order. All effects and verdicts must agree. Document that the demo recreates synthetic pauses in isolated test stores.

---

<a id="section-10"></a>

## Phase 6 — Reuse the checker for renewals

*Week 4  /  6 hours*

A customer approves a monthly renewal. A plan update changes the default billing period to annual while the request is paused. The same plan identifier could now authorize an entirely different charge.

### Freeze a second kind of promise

Use synthetic subscription SUB-17 with a reviewed charge of USD 12.00 (1,200 cents), next charge date 2027-02-01 and term of one month. Record the subscription ID and action type as well. Use integer amounts, a specified currency, calendar dates and an explicit number of months.

### Work through one complete matrix

| Active changes | Simulated approved outcome | Expected finding |
| --- | --- | --- |
| Original | USD 12.00 for one month on the reviewed date. | Match. |
| New adapter only | Explicitly request the reviewed price and one-month term. | Match. |
| New plan data only | Old code follows the new annual default of USD 120.00 for 12 months. | Hold for changed price and term. |
| Both | The adapter selects the still-supported monthly terms explicitly. | Match. Adapter first avoids the hold. |

### Implement only the domain-specific parts

- [ ] Add a renewal proposal and a pure billing simulator. Record a simulated renewal event. Do not contact a payment service.
- [ ] Compare the reviewed fields with the event. Share the decision, action-count, coverage and rollout checks with shipping. Use two explicit functions for the two domains.
- [ ] Run both decisions in all four version states. For this one request, expect eight results. Independently change only the currency, next charge date, term, amount and subscription ID in separate negative tests.
- [ ] Remove monthly availability altogether. An unavailable reviewed term requires a fresh customer decision. An unresolved final state must prevent planning.

### What the second workflow proves

The checker needs business knowledge to interpret an effect. The planner only needs sets of request IDs. Keep request IDs unique across workflows if they share a run. Only combine workflows when the component versions describe the same release.

> **Exit test** — The renewal suite catches every seeded single-field change, duplicate charge and write on rejection. The search code and all shipping tests remain unchanged.

---

<a id="section-11"></a>

## Phase 7  /  Local CI — Make the release decision reproducible

*Week 5  /  14 hours total*

Start with a small CLI during phases 1–3. In week 5, freeze its interface, test the exit codes and package the same program in Docker. A reviewer should be able to predict the result before reading the implementation.

### Proposed commands and expected behavior

```text
python -m approvaldiff scan --candidate broken --gate
python -m approvaldiff scan --candidate fixed --order B,A --gate
python -m approvaldiff scan --candidate fixed --order A,B --gate
python -m approvaldiff plan --input fixtures/challenge.json --gate
python -m pytest -q
```

| Gate result | What the report says | Expected process exit |
| --- | --- | --- |
| Unsafe endpoint | Broken candidate has four wrong final quantities. There is no valid plan. | 1 · block |
| Holds required | The chosen B → A route risks S-06 and B-24. The challenge optimum also needs two holds. | 1 · block, keep recommendation |
| Clean rollout | Fixed A → B has full coverage, safe endpoints and no intermediate holds. | 0 · pass for this exact order |
| Incomplete or invalid | A required result, valid report, version, input or proven answer is missing. | 2 · error and block |

### Report contract

Include run ID, input snapshot ID, candidate and component versions, schema version, requested order, expected and received key counts, missing or invalid keys, endpoint findings, chosen route, recommended route, per-step affected and newly held IDs, their union, reasons and gate decision. Include all observed actions or a reference to their file. Redact personal data.

Validate that the requested order contains every component exactly once. Recompute the cost from the chosen path. A safer recommendation never changes the verdict for a different selected route. If no order is specified, label the evaluated recommendation. A standalone puzzle table is useful for testing the solver. A release requires verified replay evidence.

### Build one repeatable pipeline

- [ ] On every pull request, install pinned dependencies, run tests, build the image and run the offline fixtures with synthetic inputs. Save reports even on failure.
- [ ] Assert that deliberately unsafe fixtures return their expected blocked codes. Keep the actual candidate gate as a separate required check. An unexpected success on a negative fixture fails the test suite.
- [ ] Compare normalized local and container reports, ignoring run IDs and timings. Test with external networking disabled and confirm the demo still works.

> **Exit test** — A clean case passes, the two unsafe cases block, and a missing report fails CI even if the process returned zero.

---

<a id="section-12"></a>

## Phase 7  /  AWS — Run one isolated task from CI

*Week 5  /  Part of phase 7*

Use a single short-lived ECS Fargate task to demonstrate the release check. The task reads a versioned synthetic input, runs the same CLI and writes a report. This phase requires an AWS test account, a budget and an approved network setup.

### Keep cloud permissions narrow

| Resource | Purpose | Boundary |
| --- | --- | --- |
| GitHub Actions and OIDC | Authenticate a trusted release workflow with a short-lived AWS role. | Restrict the repository and deployment environment. Untrusted pull requests run offline tests only. |
| ECR and ECS | Store the tested image and launch one pinned task definition. | Pin the image digest. Scope who can start tasks and pass the named roles. |
| Execution role | Let ECS pull the image and deliver container logs. | Keep infrastructure permissions separate from application data access. |
| Task role and S3 | Read the named snapshot version and write under the run's report prefix. | No live order data, fulfillment credentials, shipment or billing permissions. |
| CloudWatch and networking | Correlate logs by run ID and allow access to required AWS endpoints. | Bound log retention. Keep production systems unreachable. |

### Release workflow in order

1. Prepare a test bucket with versioning, a private image repository, a log group, a task definition and test networking. Record region, retention and resource names. Set a spending alert and a cleanup date before provisioning.
2. Run local checks, publish the image, record its digest and upload the input plus manifest. Pass only the run ID, immutable input references, requested order and output location to the task.
3. Start one task. Check for launch failures and wait with a deadline. Inspect the correct container's exit code, stop reason and report. A stopped task alone does not establish success.
4. Validate the report's schema, run ID, image and snapshot identity, complete manifest and verdict. Allow promotion only when all evidence agrees with exit 0. Fail on timeout, missing exit code, stale report or contradictory evidence.
5. Retain the report and logs for the demo. Stop leftover tasks and remove unused test resources after measurement. Include storage, networking and logs in the cost review.

> **Exit test** — Run a clean candidate and a blocked one. Then try a missing input, a stale report and a timeout. Save evidence of each decision. If AWS access is unavailable, mark the cloud test pending and report the local result separately.

---

<a id="section-13"></a>

## Phase 8  /  Evaluation — Measure what the checker catches

*Week 6  /  12 hours total*

Keep the brief's example outcomes separate from measurements you collect. A demonstration with six synthetic orders establishes specific failure modes. It cannot establish the frequency of failures in a real business.

### Compare three checks on the same labeled inputs

| Method | Question | Known blind spot to test |
| --- | --- | --- |
| Argument comparison | Did any raw tool field change? | Same quantity with a new unit default. |
| Final effect only | Would the final versions honor the reviewed promise? | A catalog-first repair can pass at the end. |
| Every state on the route | Would each decision be safe at each step of the chosen order? | Results depend on complete snapshots and faithful simulation. |

Before running the tools, label the expected safe and unsafe request–route pairs independently. Include clean controls, code-only, data-only, either-change, combined-only, wrong-destination, duplicate-action and rejected-write examples. Keep unknown evidence in a separate count.

- [ ] For each method, record missed unsafe pairs divided by labeled unsafe pairs and false alarms divided by labeled safe pairs. Publish the counts and denominators. Mark an empty denominator as unavailable.
- [ ] Compare the greedy, exhaustive and optimized planner on identical tables. Report cost, route validity, agreement with the oracle and the number of distinct holds saved. Include cases where both algorithms tie.

### Benchmark before scaling

Use a small grid such as 3, 5, 7 and 9 components with 10 and 100 requests. Record seeds, hardware, software versions and overlap patterns. Time replay and planning separately. Cap slow experiments and label timeouts. Only compare exhaustive runs that finish on the same inputs.

Warm up once and run 20 measured trials for affordable cases. Publish median, p95, peak memory and the largest completed case within a stated time and memory budget. Record the timing method and include raw samples. If AWS runs are limited, show their individual timings separately.

### Evaluate the human-facing parts

If using a model, have a peer label unseen synthetic prompts for clarification and field accuracy. Optionally record results in LangSmith. For a usability pilot, ask a consenting developer to identify the risky order in two comparable scenarios, with and without the report. Vary order across participants and report time, mistakes and sample size.

> **Exit test** — A reader can regenerate each reported number from a command, fixture and recorded environment. Report untested features and skipped trials explicitly.

---

<a id="section-14"></a>

## Phase 8  /  Interview prep — Explain the project in one minute

*Week 6  /  Part of phase 8*

Open the repository with the one-filter incident. State which parts you built, credit the source examples, and give the shortest command that reproduces the failure. Keep a small checked-in report for readers who want to inspect the result first.

### Demo script

| Time | Show | Explain |
| --- | --- | --- |
| 0–12 s | The original F-12 approval and identical arguments. | “The manager saw one piece. A change in how quantity is interpreted would ship twelve.” |
| 12–25 s | The four-column outcome table, especially K-08. | “A code test and a data test both pass here. The combination fails.” |
| 25–38 s | The fixed adapter in both rollout orders. | “Both endpoints are safe. Updating the catalog first exposes two orders to old workers.” |
| 38–52 s | A → B → C versus B → A → C on the independent challenge. | “Q and R occur twice, but each request needs only one hold. This route saves one hold.” |
| 52–60 s | One measured limit and one remaining risk. | Give your actual largest completed input. Explain that isolation and worker drain need operator enforcement. |

### Prepare to answer these questions from memory

| Interview question | Short answer to defend |
| --- | --- |
| Why save a promise and a raw call? | The call omits a unit that the manager understood. The promise provides an independent expected outcome. |
| Why check both decisions? | A rejected action must produce zero writes. Checking approvals alone misses that failure. |
| Why does greedy fail? | It counts today's exposure without accounting for which requests reappear later. |
| Why retain sets at each state? | Equal costs can describe different requests. A subset always stays at least as good under the same future unions. |
| Why start with Python sets? | I can demonstrate the invariant directly, then measure whether a more compact representation is worth it. |
| Where does the model belong? | It proposes or asks for clarification. A deterministic checker evaluates the saved proposal and simulated consequences. |

> **Portfolio handoff** — Publish setup instructions, one architecture diagram, the two fixture sources, a test command, a decision report, a benchmark table and limitations. Claim only work you implemented and results you measured.

---

<a id="section-15"></a>

## Phase 9  /  Optional extension — Add workers only for a measured delay

*After measurement  /  12–20 hours*

If one worker misses the chosen scan-time budget, determine whether replay or planning dominates. Parallel replay helps when independent simulation jobs are the bottleneck. It cannot fix an explosion in the number of deployment orders.

### Minimal distributed design

```text
Run manifest -> SQS replay jobs -> ECS workers -> PostgreSQL on RDS
       |                                                  |
       +------------ exact key reconciliation <-----------+
                                  |
                            planner and gate
```

| Table | Essential fields | Invariant |
| --- | --- | --- |
| `runs` | Run ID, candidate, immutable snapshot, expected manifest, status and deadline. | A run is bound to one release and input set. |
| `results` | Run ID, checkpoint ID, version set, decision, outcome and reason. | One committed row per complete replay key. |
| `effects` | Replay key, sequence number, action type and simulated payload. | Append observed events in order. Two actions within one attempt stay visible. |

### Handle redelivery without hiding duplicate effects

1. Enqueue one job per expected key. Include input references and keep the simulator isolated. Set an appropriate visibility timeout and bounded retry policy. Send repeatedly failing jobs to a dead-letter queue.
2. Compute the result and ordered events in memory. In one database transaction, insert the unique result and its effect rows. If the same key already exists, verify that the recorded outcome and events agree. A conflict blocks the run.
3. Commit before acknowledging the queue message. A repeated delivery must not append another copy of the committed event list. Retain attempts in a separate diagnostic log if needed.
4. Reconcile exact keys with the manifest. A missing, failed, dead-lettered or contradictory job keeps the gate closed. Never treat an empty queue as proof of completion.

### Demonstrate the failure deliberately

- [ ] Terminate a test worker after commit and before acknowledgment. Verify redelivery leaves one result and one expected action. Repeat with a rejected decision and expect no action.
- [ ] Make one simulation emit two shipments. Confirm both events remain and the checker flags a mismatch. Also test a mid-transaction failure and retry.
- [ ] Compare one worker with several on identical inputs, including startup and coordination time. Retain the simple worker if the measured benefit is negligible.

> **Limit** — Database uniqueness prevents duplicate replay records. It cannot guarantee real-world exactly-once shipping. The project never dispatches an order.

---

<a id="section-16"></a>

## Execution checklist — Track progress by working demos

*Six weeks  /  84 hours budgeted*

Use this as the weekly checklist. Finish the smallest test that proves each milestone before adding another dependency. If time is tight, keep the checker, exact solver, negative tests and evidence first.

### Weekly checkpoints

| Week | Proposed allocation | Show at the end of the week |
| --- | --- | --- |
| 1 | Setup 3 h, simulator 7 h, replay 4 h. | The 1-versus-12 test and the broken fixture table. |
| 2 | Replay 6 h, exhaustive planner 8 h. | Both fixed orders, 96 three-component replays and all six challenge scores. |
| 3 | Exact search 12 h, workflow setup 2 h. | The four-component counterexample and seeded oracle comparison. |
| 4 | Workflow 8 h, renewals 6 h. | Paused approvals resume across versions. An annual default triggers a billing mismatch. |
| 5 | Container, CI and one AWS task 14 h. | A successful check, a blocked order and an infrastructure failure. |
| 6 | Evaluation and demo 12 h, buffer 2 h. | Saved raw results, measured limits and the one-minute walkthrough. |

### First coding session  /  90 minutes within phases 0–1

- [ ] **0–15 min** — Create the package, test directory and virtual environment. Verify a smoke test runs.
- [ ] **15–35 min** — Write the F-12 promise and the raw call by hand. Add the expected one-piece outcome independently.
- [ ] **35–65 min** — Implement the original and broken unit rules for one SKU. Capture events in a fresh list. Observe the failed promise comparison.
- [ ] **65–90 min** — Assert that the checker detects 12 versus 1, that rejection records nothing and that the input remains unchanged. Save the first passing regression tests.

### Reading map and assumptions

**Project inputs.** ApprovalDiff Problem Statement, sections 1–3, defines the safety and optimization requirements. The project brief supplies the six-order matrix on page 5, the planning challenge on page 6, the cloud outline on page 7 and evidence goals on page 8. Pages 2–4 inform the interview preparation.

**Implementation references.** [LangGraph interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts), [replay and forks](https://docs.langchain.com/oss/python/langgraph/use-time-travel), [compatibility](https://docs.langchain.com/oss/python/langgraph/backward-compatibility), [LangChain agents](https://docs.langchain.com/oss/python/langchain/agents), [ECS tasks](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/standalone-tasks.html), [task roles](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/task-iam-roles.html), [GitHub OIDC](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws), [SQS redelivery](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/standard-queues-at-least-once-delivery.html) and [rollback safety](https://aws.amazon.com/builders-library/ensuring-rollback-safety-during-deployments/).

> **Starting point** — The workspace contains the two source documents. The referenced starter ZIP is absent. Rebuild the synthetic examples from the supplied tables. All commands, estimates, policies and additional fixtures in this plan are proposed work.
