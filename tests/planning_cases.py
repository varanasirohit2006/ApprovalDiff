"""Deterministic Phase 4 tables shared by correctness tests and local measurement."""

from random import Random

from approvaldiff.planner import UnsafeState, UnsafeTable


DEFAULT_SEED = 40817
PATTERNS = ("sparse", "dense", "high_overlap")


def seeded_cases(seed: int = DEFAULT_SEED):
    """Yield exactly 40 complete, clean-endpoint tables for each k from 2 through 6.

    Each component count covers 1-20 request IDs twice. Sparse and dense tables
    independently include IDs with probabilities 0.1 and 0.8. High-overlap
    tables include the same first 75% of request IDs at every intermediate
    state, plus each remaining ID independently with probability 0.2.
    """
    generator = Random(seed)
    for component_count in range(2, 7):
        components = tuple(chr(ord("A") + index) for index in range(component_count))
        for index in range(40):
            pattern = PATTERNS[index % len(PATTERNS)]
            request_count = index % 20 + 1
            requests = tuple(f"R{number:02d}" for number in range(request_count))
            core_size = max(1, 3 * request_count // 4)
            states = []
            for mask in range(1 << component_count):
                active = tuple(component for bit, component in enumerate(components) if mask & (1 << bit))
                if mask in (0, (1 << component_count) - 1):
                    unsafe_ids = ()
                elif pattern == "high_overlap":
                    unsafe_ids = requests[:core_size] + tuple(
                        request_id for request_id in requests[core_size:] if generator.random() < 0.2)
                else:
                    probability = 0.1 if pattern == "sparse" else 0.8
                    unsafe_ids = tuple(request_id for request_id in requests
                                       if generator.random() < probability)
                states.append(UnsafeState(active, unsafe_ids))
            case_id = f"k{component_count}-{pattern}-{index:02d}"
            yield case_id, UnsafeTable(components, requests, tuple(states))
