"""The raster the CAPTCHA pictures are drawn on."""

import pytest

from shieldon.imaging import font
from shieldon.imaging.canvas import Canvas, blend_table
from shieldon.imaging.quantize import MAX_COLORS, quantize


@pytest.mark.parametrize(
    ("width", "height", "channels"),
    [
        pytest.param(0, 1, 3, id="no width"),
        pytest.param(1, 0, 3, id="no height"),
        pytest.param(1, 1, 2, id="two channels"),
    ],
)
def test_refuses_an_empty_canvas_or_odd_channels(width: int, height: int, channels: int) -> None:
    with pytest.raises(ValueError, match="at least 1x1 with 3 or 4 channels"):
        Canvas(width, height, channels)


def test_sets_and_fills_pixels_clipped_to_the_canvas() -> None:
    canvas = Canvas(4, 3)
    canvas.set(-1, 0, (9, 9, 9))
    canvas.set(4, 0, (9, 9, 9))
    canvas.set(0, 3, (9, 9, 9))
    canvas.set(1, 1, (1, 2, 3))
    canvas.fill(3, 2, 2, 9, (5, 5, 5))
    canvas.fill(10, 10, 20, 20, (7, 7, 7))
    canvas.fill(-5, -5, -1, -1, (7, 7, 7))

    assert canvas.get(1, 1) == (1, 2, 3)
    assert canvas.get(2, 2) == canvas.get(3, 2) == (5, 5, 5)
    assert canvas.pixels.count(9) == 0
    assert canvas.pixels.count(7) == 0


def test_blends_colours_by_pixel_and_by_span() -> None:
    canvas = Canvas(3, 2, 4)
    canvas.fill(0, 0, 2, 1, (100, 100, 100, 255))
    canvas.blend(0, 0, (200, 0, 255), 0.5)
    canvas.blend(5, 5, (200, 0, 255), 0.5)
    tables = [blend_table(0, 0.5), blend_table(255, 1.0), blend_table(255, 0.0)]
    canvas.blend_span(1, -3, 1, tables)
    canvas.blend_span(2, 0, 2, tables)
    canvas.blend_span(1, 3, 9, tables)

    assert canvas.get(0, 0) == (150, 50, 178, 255)
    assert canvas.get(0, 1) == canvas.get(1, 1) == (50, 255, 100, 255)
    assert canvas.get(2, 1) == (100, 100, 100, 255)


@pytest.mark.parametrize(
    ("start", "end", "thickness", "painted"),
    [
        pytest.param((0, 0), (3, 1), 1, {(0, 0), (1, 0), (2, 1), (3, 1)}, id="shallow, one wide"),
        pytest.param(
            (0, 0),
            (1, 3),
            2,
            {(0, 0), (1, 0), (0, 1), (1, 1), (1, 2), (2, 2), (1, 3), (2, 3)},
            id="steep, two wide",
        ),
        pytest.param(
            (3, 0), (0, 0), 2, {(x, y) for x in range(4) for y in range(2)}, id="backwards"
        ),
        pytest.param((2, 2), (2, 2), 1, {(2, 2)}, id="a point"),
    ],
)
def test_draws_thick_lines(
    start: tuple[int, int], end: tuple[int, int], thickness: int, painted: set[tuple[int, int]]
) -> None:
    canvas = Canvas(4, 4)
    canvas.line(*start, *end, (255, 255, 255), thickness)

    assert {(x, y) for x in range(4) for y in range(4) if canvas.get(x, y)[0]} == painted


def test_resamples_a_region_bilinearly() -> None:
    canvas = Canvas(4, 2)
    canvas.fill(0, 0, 1, 1, (0, 0, 0))
    canvas.fill(2, 0, 3, 1, (200, 100, 50))

    smaller = canvas.resampled((0, 0, 4, 2), 2, 1)
    larger = canvas.resampled((1, 0, 2, 1), 4, 1)

    assert [smaller.get(x, 0) for x in range(2)] == [(0, 0, 0), (200, 100, 50)]
    assert [larger.get(x, 0) for x in range(4)] == [
        (0, 0, 0),
        (50, 25, 13),
        (150, 75, 38),
        (200, 100, 50),
    ]
    assert canvas.resampled((3, 1, 1, 1), 2, 2).get(1, 1) == (200, 100, 50)


def test_refuses_to_resample_a_canvas_with_alpha() -> None:
    with pytest.raises(ValueError, match="Only an RGB canvas"):
        Canvas(2, 2, 4).resampled((0, 0, 2, 2), 1, 1)


def test_keeps_up_to_256_colours_exactly() -> None:
    canvas = Canvas(16, 16)
    for i in range(256):
        canvas.set(i % 16, i // 16, (i, 255 - i, i // 2))

    palette, indices = quantize(canvas)

    assert len(palette) == 256
    assert [palette[index] for index in indices] == [
        canvas.get(x, y) for y in range(16) for x in range(16)
    ]


def test_cuts_more_colours_down_to_256_near_the_originals() -> None:
    canvas = Canvas(64, 64)
    for y in range(64):
        for x in range(64):
            canvas.set(x, y, (x * 4, y * 4, (x * y) % 256))

    palette, indices = quantize(canvas)

    assert len(palette) == MAX_COLORS
    assert len(indices) == 64 * 64
    worst = max(
        max(abs(a - b) for a, b in zip(palette[indices[y * 64 + x]], canvas.get(x, y), strict=True))
        for y in range(64)
        for x in range(64)
    )
    assert worst < 64


def test_quantizes_a_single_colour_to_one_entry() -> None:
    canvas = Canvas(3, 3)
    canvas.fill(0, 0, 2, 2, (4, 5, 6))

    assert quantize(canvas) == ([(4, 5, 6)], bytes(9))


def test_draws_the_letters_and_digits_of_its_font_scaled() -> None:
    canvas = Canvas(font.WIDTH * 2, font.HEIGHT * 2)
    font.draw(canvas, 0, 0, "I", (255, 255, 255), 2)

    assert set(font.CHARACTERS) == set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789")
    # ".###." on top: the second dot is two pixels in, two pixels square.
    assert canvas.get(2, 0) == canvas.get(3, 1) == (255, 255, 255)
    assert canvas.get(1, 1) == canvas.get(0, 2) == (0, 0, 0)

    with pytest.raises(KeyError):
        font.draw(canvas, 0, 0, "a", (255, 255, 255))
