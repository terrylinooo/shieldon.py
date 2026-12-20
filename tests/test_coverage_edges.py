"""CoverageEdgesTest.php: the corners the other tests leave."""

import hashlib
import hmac
import json
import os
import shutil
from pathlib import Path

import pytest

from shieldon.captcha.form_options import FormOptions
from shieldon.captcha.slider_captcha import SliderCaptcha
from shieldon.clock.frozen_clock import FrozenClock
from shieldon.components.glob import Glob
from shieldon.enums.stage_cost import StageCost
from shieldon.honeypot.invalid_trap_file import InvalidTrapFile
from shieldon.honeypot.trap_set import TrapSet
from shieldon.imaging import png
from shieldon.imaging.canvas import Canvas
from shieldon.inspection.visitor import Visitor
from shieldon.storage.in_memory_counter_store import InMemoryCounterStore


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


def _cache_name(directory: Path, file: Path, secret: str) -> Path:
    """Where SliderCaptcha keeps the scaled copy of ``file`` for a 320 x 160 puzzle."""
    real = os.path.realpath(file)
    stat = file.stat()
    stamp = "|".join((real, str(int(stat.st_mtime)), str(stat.st_size), "320", "160"))
    family = (
        "shieldon-slider-"
        + hmac.new(secret.encode(), real.encode(), hashlib.sha256).hexdigest()[:24]
    )
    version = hmac.new(secret.encode(), stamp.encode(), hashlib.sha256).hexdigest()[:16]
    return directory / f"{family}-{version}.png"


def test_slider_captcha_background_disk_cache_reads_valid_entries_ignores_corrupt_entries_and_tolerates_unwritable_cache_paths(  # noqa: E501
    tmp_path: Path,
) -> None:
    def make_background(path: Path, width: int = 800, height: int = 400) -> Path:
        canvas = Canvas(width, height)
        canvas.fill(0, 0, width - 1, height - 1, (12, 110, 109))
        path.write_bytes(png.encode(canvas, level=1))
        return path

    backgrounds = [make_background(tmp_path / f"bg{i}.png") for i in range(1, 6)]
    cache_directory = tmp_path / "cache"
    secret = "s" * 32
    clock = FrozenClock(1_767_225_600)
    counters = InMemoryCounterStore(clock)
    visitor = Visitor("192.0.2.1")
    options = FormOptions("en")
    SliderCaptcha._pictures.clear()

    def render(background: Path, directory: Path) -> str:
        captcha = SliderCaptcha(
            secret, counters, clock, backgrounds=[background], cache_directory=directory
        )
        return captcha.form(visitor, options)

    # 1. The first render scales 800x400 to 640x320 and writes a copy in the cache directory.
    assert "data:image/" in render(backgrounds[0], cache_directory)
    written = sorted(cache_directory.glob("*.png"))
    assert len(written) == 1

    # 2. A valid copy seeded for bg2 is read from disk: nothing kept in the process yet.
    shutil.copyfile(written[0], _cache_name(cache_directory, backgrounds[1], secret))
    assert "data:image/" in render(backgrounds[1], cache_directory)

    # 3. A corrupt copy seeded for bg3 is refused, and the file decoded again.
    _cache_name(cache_directory, backgrounds[2], secret).write_bytes(b"not-a-png")
    assert "data:image/" in render(backgrounds[2], cache_directory)

    # A copy with a PNG header but a torn body is refused as well.
    torn = _cache_name(cache_directory, backgrounds[3], secret)
    torn.write_bytes(written[0].read_bytes()[:60])
    assert "data:image/" in render(backgrounds[3], cache_directory)

    # 4. A cache directory that cannot be made (its parent is a file): keep() gives up.
    blocker = tmp_path / "blocker"
    blocker.write_text("x")
    SliderCaptcha._pictures.clear()
    assert "data:image/" in render(backgrounds[3], blocker / "nested")

    # 5. A directory where the copy should go: the rename fails, and nothing is left behind.
    readonly = tmp_path / "readonly"
    readonly.mkdir()
    _cache_name(readonly, backgrounds[4], secret).mkdir()
    assert "data:image/" in render(backgrounds[4], readonly)
    assert [path.name for path in readonly.iterdir()] == [
        _cache_name(readonly, backgrounds[4], secret).name
    ]

    SliderCaptcha._pictures.clear()
