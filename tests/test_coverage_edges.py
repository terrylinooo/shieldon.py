"""CoverageEdgesTest.php, the cases whose code is ported.

The SliderCaptcha disk cache case arrives with the CAPTCHAs (stage 5).
"""

import json

import pytest

from shieldon.components.glob import Glob
from shieldon.enums.stage_cost import StageCost
from shieldon.honeypot.invalid_trap_file import InvalidTrapFile
from shieldon.honeypot.trap_set import TrapSet


def test_glob_matches_returns_false_when_a_middle_segment_is_missing() -> None:
    assert not Glob.matches("a*b*c", "aXc")
    assert Glob.matches("a*b*c", "axbxc")


def test_stage_cost_rank_orders_costs_from_cheapest_to_dearest() -> None:
    assert StageCost.MEMORY.rank() == 0
    assert StageCost.DATABASE.rank() == 1
    assert StageCost.COUNTERS.rank() == 2
    assert StageCost.DNS.rank() == 3


def test_trap_set_from_json_rejects_iso_like_but_impossible_calendar_dates() -> None:
    document = json.dumps(
        {"version": TrapSet.VERSION, "generated_at": "2026-99-99T00:00:00+00:00", "traps": []}
    )

    with pytest.raises(InvalidTrapFile, match="generated_at"):
        TrapSet.from_json(document)
