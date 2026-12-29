from dataclasses import replace

import pytest

from approvaldiff.models import Adapter, CarrierRules, CarrierVersion, EffectRecorder
from approvaldiff.replay import ReplayKey


@pytest.mark.parametrize("value", [True, 0, -1, 1.5, "48", None])
def test_replay_limits_require_positive_integers(value, replay_run):
    with pytest.raises(ValueError, match="max_replays"):
        replace(replay_run, max_replays=value)


def test_unknown_or_reversed_versions_are_not_business_holds(replay_run, carriers):
    for changes in ({"candidate": "fixed"}, {"candidate": Adapter.ORIGINAL},
                    {"catalogs": tuple(reversed(replay_run.catalogs))},
                    {"carriers": tuple(reversed(carriers))}, {"carriers": (carriers[0],)}):
        with pytest.raises(ValueError):
            replace(replay_run, **changes)
    with pytest.raises(ValueError, match="carrier version"):
        CarrierRules(1, "unknown", ())
    with pytest.raises(ValueError, match="Duplicate carrier SKU"):
        CarrierRules(1, CarrierVersion.NEW, ("F-12", "F-12"))


def test_invalid_replay_decision_and_recorder_payload_are_errors():
    with pytest.raises(ValueError, match="Decision"):
        ReplayKey("run", "checkpoint", (), "approve")
    with pytest.raises(ValueError, match="Effect records"):
        EffectRecorder().append({"pieces": 12})
