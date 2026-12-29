"""Isolated replay execution and exact reconciliation against a bounded manifest."""

from collections import Counter
from copy import deepcopy
from dataclasses import asdict, dataclass, field
from hashlib import sha256
from itertools import combinations
import json
from uuid import uuid4

from .checker import Comparison, compare
from .models import (Adapter, CarrierRules, CarrierVersion, Catalog, CatalogVersion,
                     Decision, EffectRecorder, Proposal, Result, Snapshot, Versions,
                     require_positive_int, require_text)
from .shipping import simulate


def _digest(value: object) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return sha256(payload.encode("utf-8")).hexdigest()


def component_sets(components: tuple[str, ...]) -> tuple[tuple[str, ...], ...]:
    return tuple(state for size in range(len(components) + 1)
                 for state in combinations(components, size))


@dataclass(frozen=True)
class ReplayRun:
    snapshot: Snapshot
    candidate: Adapter
    catalogs: tuple[Catalog, ...]
    run_id: str = field(default_factory=lambda: str(uuid4()))
    carriers: tuple[CarrierRules, ...] = ()
    max_replays: int = 10_000

    def __post_init__(self) -> None:
        require_text(self.run_id, "run_id")
        require_positive_int(self.max_replays, "max_replays")
        if not isinstance(self.snapshot, Snapshot):
            raise ValueError("snapshot must be a Snapshot")
        if not isinstance(self.candidate, Adapter) or self.candidate not in (Adapter.BROKEN, Adapter.FIXED):
            raise ValueError("candidate must be the broken or fixed Adapter")
        if (not isinstance(self.catalogs, tuple) or len(self.catalogs) != 2
                or any(not isinstance(c, Catalog) for c in self.catalogs)
                or tuple(c.version for c in self.catalogs) != (CatalogVersion.OLD, CatalogVersion.NEW)):
            raise ValueError("catalogs must contain the old and new catalogs, in that order")
        if (not isinstance(self.carriers, tuple) or len(self.carriers) not in (0, 2)
                or any(not isinstance(c, CarrierRules) for c in self.carriers)):
            raise ValueError("carriers must be empty or contain old and new CarrierRules")
        if (self.carriers and tuple(c.version for c in self.carriers)
                != (CarrierVersion.OLD, CarrierVersion.NEW)):
            raise ValueError("carriers must contain old and new versions, in that order")

    @property
    def components(self) -> tuple[str, ...]:
        return ("A", "B", "C") if self.carriers else ("A", "B")


@dataclass(frozen=True)
class ReplayKey:
    run_id: str
    checkpoint_id: str
    version_set: tuple[str, ...]
    decision: Decision

    def __post_init__(self) -> None:
        require_text(self.run_id, "run_id")
        require_text(self.checkpoint_id, "checkpoint_id")
        if not isinstance(self.version_set, tuple):
            raise ValueError("version_set must be a tuple")
        for component in self.version_set:
            require_text(component, "component")
        if len(set(self.version_set)) != len(self.version_set):
            raise ValueError("Duplicate component in version_set")
        object.__setattr__(self, "version_set", tuple(sorted(self.version_set)))
        if not isinstance(self.decision, Decision):
            raise ValueError("Replay key requires a valid Decision")


@dataclass(frozen=True)
class Manifest:
    schema_version: int
    run_id: str
    snapshot_id: str
    snapshot_digest: str
    input_digest: str
    candidate: Adapter
    components: tuple[str, ...]
    expected_keys: tuple[ReplayKey, ...]


@dataclass(frozen=True)
class ReplayRow:
    schema_version: int
    key: ReplayKey
    input_digest: str
    proposal: Proposal
    versions: tuple[tuple[str, str], ...]
    result: Result
    error: str | None = None


@dataclass(frozen=True)
class EvidenceIssue:
    code: str
    reason: str
    key: ReplayKey | None = None


@dataclass(frozen=True)
class Finding:
    key: ReplayKey
    approval_id: str
    comparison: Comparison


@dataclass(frozen=True)
class StateFindings:
    version_set: tuple[str, ...]
    unsafe_ids: tuple[str, ...]
    findings: tuple[Finding, ...]


@dataclass(frozen=True)
class VerifiedScan:
    manifest: Manifest
    rows: tuple[ReplayRow, ...]
    issues: tuple[EvidenceIssue, ...]
    states: tuple[StateFindings, ...]

    @property
    def complete(self) -> bool:
        return not self.issues

    @property
    def endpoints_safe(self) -> bool:
        return self.complete and not self.states[0].unsafe_ids and not self.states[-1].unsafe_ids

    def state(self, active: tuple[str, ...]) -> StateFindings:
        if not self.complete:
            raise ValueError("Incomplete evidence cannot supply rollout states")
        key = tuple(sorted(active))
        return next(state for state in self.states if state.version_set == key)


def build_manifest(run: ReplayRun) -> Manifest:
    expected_count = len(run.snapshot.proposals) * (1 << len(run.components)) * len(Decision)
    # Check the bound before constructing states, keys, or result storage.
    if expected_count > run.max_replays:
        raise ValueError(f"Replay limit exceeded: {expected_count} required, limit {run.max_replays}")
    snapshot_data = asdict(run.snapshot)
    input_data = {"schema_version": 1, "snapshot": snapshot_data,
                  "candidate": run.candidate.value, "catalogs": [asdict(c) for c in run.catalogs],
                  "carriers": [asdict(c) for c in run.carriers]}
    keys = tuple(ReplayKey(run.run_id, proposal.checkpoint_id, active, decision)
                 for proposal in sorted(run.snapshot.proposals, key=lambda p: p.checkpoint_id)
                 for active in component_sets(run.components) for decision in Decision)
    return Manifest(1, run.run_id, run.snapshot.snapshot_id, _digest(snapshot_data),
                    _digest(input_data), run.candidate, run.components, keys)


def versions_for(run: ReplayRun, active: tuple[str, ...]) -> Versions:
    if len(set(active)) != len(active) or not set(active) <= set(run.components):
        raise ValueError("Unknown or duplicate active component")
    carrier = run.carriers[int("C" in active)] if run.carriers else None
    return Versions(run.candidate if "A" in active else Adapter.ORIGINAL,
                    run.catalogs[int("B" in active)], carrier)


def version_labels(versions: Versions) -> tuple[tuple[str, str], ...]:
    labels = (("A", versions.adapter.value), ("B", versions.catalog.version.value))
    if versions.carrier is not None:
        labels += (("C", versions.carrier.version.value),)
    return labels


def execute(run: ReplayRun, manifest: Manifest, *, runner=simulate) -> tuple[ReplayRow, ...]:
    if manifest != build_manifest(run):
        raise ValueError("Manifest does not match this run's pinned inputs")
    proposals = {p.checkpoint_id: p for p in run.snapshot.proposals}
    rows = []
    for key in manifest.expected_keys:
        proposal = deepcopy(proposals[key.checkpoint_id])
        original_versions = versions_for(run, key.version_set)
        versions = deepcopy(original_versions)
        recorder = EffectRecorder()
        error = None
        try:
            result = runner(proposal, versions, key.decision, recorder=recorder)
            if not isinstance(result, Result) or result.effects != recorder.effects:
                raise ValueError("Simulator result disagrees with the recorded attempted actions")
            if proposal != proposals[key.checkpoint_id] or versions != original_versions:
                raise ValueError("Simulator mutated its pinned inputs")
        except Exception as failure:
            # Attempted writes remain visible even when execution fails afterwards.
            result = Result(effects=recorder.effects)
            error = f"{type(failure).__name__}: {failure}"
        rows.append(ReplayRow(1, key, manifest.input_digest, proposal,
                              version_labels(original_versions), result, error))
    return tuple(rows)


def verify(run: ReplayRun, rows: tuple[ReplayRow, ...], *,
           manifest: Manifest | None = None) -> VerifiedScan:
    expected = build_manifest(run)
    issues = []
    if manifest is not None and manifest != expected:
        issues.append(EvidenceIssue("manifest_mismatch", "Manifest differs from the pinned run"))
    if not isinstance(rows, tuple):
        raise ValueError("Replay rows must be an immutable tuple")
    if len(rows) > run.max_replays:
        raise ValueError(f"Result limit exceeded: {len(rows)} received, limit {run.max_replays}")
    expected_keys = set(expected.expected_keys)
    counts = Counter()
    first_rows = {}
    proposals = {p.checkpoint_id: p for p in run.snapshot.proposals}
    findings = []
    for row in rows:
        if not isinstance(row, ReplayRow) or not isinstance(row.key, ReplayKey):
            issues.append(EvidenceIssue("invalid_row", "Unreadable replay result"))
            continue
        key = row.key
        counts[key] += 1
        if counts[key] > 1:
            issues.append(EvidenceIssue("duplicate_key", "More than one row for this replay key", key))
            if first_rows[key] != row:
                issues.append(EvidenceIssue("conflicting_result", "Duplicate rows disagree", key))
        else:
            first_rows[key] = row
        if key not in expected_keys:
            issues.append(EvidenceIssue("extra_key", "Unexpected replay key", key))
            continue
        proposal = proposals[key.checkpoint_id]
        if (type(row.schema_version) is not int or row.schema_version != 1
                or row.input_digest != expected.input_digest
                or row.proposal != proposal
                or row.versions != version_labels(versions_for(run, key.version_set))):
            issues.append(EvidenceIssue("binding_mismatch", "Row differs from pinned schema or inputs", key))
            continue
        if row.error is not None or not isinstance(row.result, Result):
            issues.append(EvidenceIssue("execution_error", row.error or "Missing simulation result", key))
            continue
        comparison = compare(proposal.promise, key.decision, row.result)
        findings.append(Finding(key, proposal.approval_id, comparison))
    for key in expected.expected_keys:
        if counts[key] == 0:
            issues.append(EvidenceIssue("missing_key", "Required replay result is absent", key))
    # No usable state table is released when any evidence is invalid or incomplete.
    states = ()
    if not issues:
        by_key = {finding.key: finding for finding in findings}
        findings = [by_key[key] for key in expected.expected_keys]
        rows = tuple(first_rows[key] for key in expected.expected_keys)
        states = tuple(StateFindings(
            active, tuple(sorted({finding.approval_id for finding in findings
                                 if finding.key.version_set == active
                                 and finding.comparison.status != "match"})),
            tuple(finding for finding in findings if finding.key.version_set == active
                  and finding.comparison.status != "match"))
            for active in component_sets(run.components))
    return VerifiedScan(expected, rows, tuple(issues), states)


def scan(run: ReplayRun, *, runner=simulate) -> VerifiedScan:
    manifest = build_manifest(run)
    return verify(run, execute(run, manifest, runner=runner), manifest=manifest)


def classify(scan_result: VerifiedScan) -> tuple[dict, ...]:
    if not scan_result.complete:
        return ()
    labels = {"101": "code", "011": "data", "001": "combined_only",
              "111": "either_alone", "000": "clean"}
    baseline = set(scan_result.state(()).unsafe_ids)
    proposals = {row.proposal.approval_id: row.proposal for row in scan_result.rows}
    result = []
    for approval_id in sorted(proposals):
        if approval_id in baseline:
            result.append({"approval_id": approval_id, "bits": None, "label": "unsafe_baseline"})
            continue
        bits = "".join(str(int(approval_id in scan_result.state(active).unsafe_ids))
                       for active in (("A",), ("B",), ("A", "B")))
        result.append({"approval_id": approval_id, "bits": bits, "label": labels.get(bits, "observed")})
    return tuple(result)
