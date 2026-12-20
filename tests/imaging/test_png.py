"""The stdlib PNG encoder and decoder that stand in for GD."""

import struct
import zlib
from collections.abc import Callable, Sequence

import pytest

from shieldon.imaging import png
from shieldon.imaging.canvas import Canvas

ADAM7 = (
    (0, 0, 8, 8),
    (4, 0, 8, 8),
    (0, 4, 4, 8),
    (2, 0, 4, 4),
    (0, 2, 2, 4),
    (1, 0, 2, 2),
    (0, 1, 1, 2),
)
CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}


def chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def pack_row(samples: list[int], depth: int) -> bytes:
    if depth == 8:
        return bytes(samples)
    if depth == 16:
        return b"".join(struct.pack(">H", sample) for sample in samples)
    bits = "".join(format(sample, f"0{depth}b") for sample in samples)
    bits += "0" * (-len(bits) % 8)
    return bytes(int(bits[i : i + 8], 2) for i in range(0, len(bits), 8))


def apply_filter(kind: int, row: bytes, previous: bytes, bpp: int) -> bytes:
    out = bytearray()
    for i, value in enumerate(row):
        left = row[i - bpp] if i >= bpp else 0
        up = previous[i]
        corner = previous[i - bpp] if i >= bpp else 0
        if kind == 0:
            predicted = 0
        elif kind == 1:
            predicted = left
        elif kind == 2:
            predicted = up
        elif kind == 3:
            predicted = (left + up) >> 1
        else:
            estimate = left + up - corner
            pa, pb, pc = abs(estimate - left), abs(estimate - up), abs(estimate - corner)
            predicted = left if pa <= pb and pa <= pc else (up if pb <= pc else corner)
        out.append((value - predicted) & 0xFF)
    return bytes([kind]) + bytes(out)


def make_png(
    pixels: Sequence[Sequence[Sequence[int]]],
    color_type: int,
    depth: int,
    *,
    interlaced: bool = False,
    palette: bytes = b"",
    transparency: bytes | None = None,
) -> bytes:
    """A PNG of ``pixels`` (sample tuples), rows filtered with types 0 to 4 in turn."""
    height, width = len(pixels), len(pixels[0])
    bpp = max(1, CHANNELS[color_type] * depth // 8)
    passes = ADAM7 if interlaced else ((0, 0, 1, 1),)
    raw = bytearray()
    kind = 0
    for x0, y0, dx, dy in passes:
        rows = [
            [sample for x in range(x0, width, dx) for sample in pixels[y][x]]
            for y in range(y0, height, dy)
        ]
        rows = [row for row in rows if row]
        if not rows:
            continue
        packed = [pack_row(row, depth) for row in rows]
        previous = bytes(len(packed[0]))
        for row in packed:
            raw += apply_filter(kind % 5, row, previous, bpp)
            kind += 1
            previous = row
    header = struct.pack(">IIBBBBB", width, height, depth, color_type, 0, 0, int(interlaced))
    body = chunk(b"IHDR", header)
    if palette:
        body += chunk(b"PLTE", palette)
    if transparency is not None:
        body += chunk(b"tRNS", transparency)
    body += chunk(b"tEXt", b"Comment\x00made in a test")
    half = len(raw) // 2
    compressed = zlib.compress(bytes(raw))
    body += chunk(b"IDAT", compressed[:half]) + chunk(b"IDAT", compressed[half:])
    return png.SIGNATURE + body + chunk(b"IEND", b"")


def picture(width: int, height: int) -> list[list[tuple[int, int, int]]]:
    return [
        [((x * 37 + y * 11) % 256, (x * 5 + y * 29) % 256, (x * y) % 256) for x in range(width)]
        for y in range(height)
    ]


def rgb_of(canvas: Canvas) -> list[list[tuple[int, ...]]]:
    return [[canvas.get(x, y) for x in range(canvas.width)] for y in range(canvas.height)]


@pytest.mark.parametrize("interlaced", [False, True])
def test_reads_true_colour_pictures_with_every_filter(interlaced: bool) -> None:
    pixels = picture(13, 11)

    decoded = png.decode(make_png(pixels, 2, 8, interlaced=interlaced))

    assert rgb_of(decoded) == pixels


@pytest.mark.parametrize("interlaced", [False, True])
def test_reads_sixteen_bit_samples_by_their_high_byte(interlaced: bool) -> None:
    pixels = picture(9, 7)
    wide = [[tuple(v * 256 + 3 for v in pixel) for pixel in row] for row in pixels]

    assert rgb_of(png.decode(make_png(wide, 2, 16, interlaced=interlaced))) == pixels


@pytest.mark.parametrize("depth", [1, 2, 4, 8, 16])
def test_reads_grey_pictures_of_every_depth(depth: int) -> None:
    top = (1 << depth) - 1
    samples = [[((x + y) % (top + 1),) for x in range(10)] for y in range(3)]
    scale = 255 / top if depth <= 8 else 1 / 257

    decoded = png.decode(make_png(samples, 0, depth))

    assert [[decoded.get(x, y)[0] for x in range(10)] for y in range(3)] == [
        [int(sample[0] * scale) for sample in row] for row in samples
    ]
    assert decoded.get(1, 0)[0] == decoded.get(1, 0)[1] == decoded.get(1, 0)[2]


@pytest.mark.parametrize("depth", [1, 2, 4, 8])
def test_reads_palette_pictures_of_every_depth(depth: int) -> None:
    colors = min(4, 1 << depth)
    palette = b"".join(bytes((10 * i, 20 * i, 30 * i)) for i in range(colors))
    samples = [[((x * 3 + y) % colors,) for x in range(7)] for y in range(5)]

    decoded = png.decode(make_png(samples, 3, depth, palette=palette))

    assert rgb_of(decoded) == [[(10 * s[0], 20 * s[0], 30 * s[0]) for s in row] for row in samples]


def test_lays_transparency_over_black_or_keeps_it() -> None:
    grey_alpha = [[(200, 255), (200, 0)], [(100, 128), (0, 255)]]
    rgba = [[(200, 100, 50, 255), (200, 100, 50, 0)], [(255, 255, 255, 128), (1, 2, 3, 255)]]

    assert rgb_of(png.decode(make_png(grey_alpha, 4, 8))) == [
        [(200, 200, 200), (0, 0, 0)],
        [(50, 50, 50), (0, 0, 0)],
    ]
    assert rgb_of(png.decode(make_png(rgba, 6, 8))) == [
        [(200, 100, 50), (0, 0, 0)],
        [(128, 128, 128), (1, 2, 3)],
    ]
    assert rgb_of(png.decode(make_png(rgba, 6, 8), channels=4)) == rgba
    assert rgb_of(png.decode(make_png(grey_alpha, 4, 8), channels=4))[0] == [
        (200, 200, 200, 255),
        (200, 200, 200, 0),
    ]


def test_reads_back_what_it_writes() -> None:
    canvas = Canvas(5, 4)
    canvas.fill(1, 1, 3, 2, (9, 8, 7))
    rgba = Canvas(3, 2, 4)
    rgba.set(1, 1, (1, 2, 3, 4))

    assert png.decode(png.encode(canvas)).pixels == canvas.pixels
    assert png.decode(png.encode(rgba), channels=4).pixels == rgba.pixels

    palette = [(0, 0, 0), (255, 0, 0)]
    encoded = png.encode_palette(2, 2, palette, bytes((0, 1, 1, 0)))
    assert rgb_of(png.decode(encoded)) == [[(0, 0, 0), (255, 0, 0)], [(255, 0, 0), (0, 0, 0)]]


def test_reads_the_header_alone() -> None:
    data = make_png(picture(3, 2), 2, 8, interlaced=True)

    assert png.header(data[:33]) == png.PngHeader(3, 2, 8, 2, interlaced=True)


@pytest.mark.parametrize(
    "data",
    [
        pytest.param(b"", id="empty"),
        pytest.param(b"GIF89a" + bytes(40), id="another format"),
        pytest.param(
            png.SIGNATURE + chunk(b"IHDR", struct.pack(">IIBBBBB", 0, 1, 8, 2, 0, 0, 0)),
            id="no width",
        ),
        pytest.param(
            png.SIGNATURE + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 5, 0, 0, 0)),
            id="no such colour type",
        ),
        pytest.param(
            png.SIGNATURE + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 4, 2, 0, 0, 0)),
            id="a depth the type lacks",
        ),
        pytest.param(
            png.SIGNATURE + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 1, 0, 0)),
            id="another compression",
        ),
        pytest.param(
            png.SIGNATURE + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 1, 0)),
            id="another filter method",
        ),
        pytest.param(
            png.SIGNATURE + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 2)),
            id="another interlace",
        ),
        pytest.param(
            png.SIGNATURE + chunk(b"IHDR", struct.pack(">IIBBBBBB", 1, 1, 8, 2, 0, 0, 0, 0)),
            id="a longer header",
        ),
    ],
)
def test_refuses_what_is_not_a_png_it_reads(data: bytes) -> None:
    assert png.header(data) is None

    with pytest.raises(png.InvalidPng, match="Not a PNG file"):
        png.decode(data)


def _replace_idat(data: bytes, raw: bytes) -> bytes:
    head = data[: data.index(b"tEXt") - 4]
    return head + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


@pytest.mark.parametrize(
    ("change", "message"),
    [
        pytest.param(lambda d: d[:-6], "truncated", id="cut in a chunk"),
        pytest.param(lambda d: d[: d.index(b"IEND") - 4], "truncated", id="no end chunk"),
        pytest.param(lambda d: d[:-1] + bytes([d[-1] ^ 1]), "corrupt", id="a wrong checksum"),
        pytest.param(
            lambda d: _replace_idat(d, b"\x05" + bytes(6)), "corrupt", id="an unknown filter"
        ),
        pytest.param(lambda d: _replace_idat(d, b"\x00\x01"), "truncated", id="too few rows"),
        pytest.param(
            lambda d: d[: d.index(b"tEXt") - 4] + chunk(b"IDAT", b"not zlib") + chunk(b"IEND", b""),
            "corrupt",
            id="not zlib",
        ),
    ],
)
def test_refuses_a_png_that_is_truncated_or_corrupt(
    change: Callable[[bytes], bytes], message: str
) -> None:
    data = make_png(picture(2, 1), 2, 8)

    with pytest.raises(png.InvalidPng, match=message):
        png.decode(change(data))


def test_refuses_a_palette_picture_without_a_usable_palette() -> None:
    samples = [[(0,), (1,)]]

    with pytest.raises(png.InvalidPng, match="no usable palette"):
        png.decode(make_png(samples, 3, 8))

    with pytest.raises(png.InvalidPng, match="no usable palette"):
        png.decode(make_png(samples, 3, 8, palette=b"\x00\x00\x00\x01"))

    with pytest.raises(png.InvalidPng, match="outside its palette"):
        png.decode(make_png(samples, 3, 8, palette=b"\x00\x00\x00"))


def test_reads_an_interlaced_picture_smaller_than_some_passes() -> None:
    pixels = picture(1, 1)

    assert rgb_of(png.decode(make_png(pixels, 2, 8, interlaced=True))) == pixels


def test_reads_palette_alphas_from_trns() -> None:
    palette = bytes((200, 100, 50, 10, 20, 30, 255, 255, 255))
    # Index 0 transparent, 1 half, 2 beyond the tRNS entries: opaque.
    samples = [[(0,), (1,), (2,)]]
    data = make_png(samples, 3, 8, palette=palette, transparency=bytes((0, 128)))

    assert rgb_of(png.decode(data)) == [[(0, 0, 0), (5, 10, 15), (255, 255, 255)]]
    assert [png.decode(data, 4).get(x, 0)[3] for x in range(3)] == [0, 128, 255]


@pytest.mark.parametrize(
    ("color_type", "depth", "pixels", "key", "expected"),
    [
        pytest.param(0, 8, [[(7,), (8,)]], struct.pack(">H", 7), [(0, 0, 0), (8, 8, 8)], id="grey"),
        pytest.param(
            0,
            2,
            [[(1,), (2,)]],
            struct.pack(">H", 1),
            [(0, 0, 0), (170, 170, 170)],
            id="grey 2-bit",
        ),
        pytest.param(
            2,
            8,
            [[(1, 2, 3), (1, 2, 4)]],
            struct.pack(">3H", 1, 2, 3),
            [(0, 0, 0), (1, 2, 4)],
            id="RGB",
        ),
        pytest.param(
            2,
            16,
            [[(0x0102, 0x0304, 0x0506), (0x0102, 0x0304, 0x0507)]],
            struct.pack(">3H", 0x0102, 0x0304, 0x0506),
            [(0, 0, 0), (1, 3, 5)],
            id="RGB 16-bit, matched on the whole sample",
        ),
        pytest.param(
            0, 8, [[(7,), (8,)]], b"\x00", [(7, 7, 7), (8, 8, 8)], id="a short tRNS is ignored"
        ),
        pytest.param(
            6,
            8,
            [[(1, 2, 3, 255), (4, 5, 6, 255)]],
            struct.pack(">3H", 1, 2, 3),
            [(1, 2, 3), (4, 5, 6)],
            id="no tRNS for colour types with alpha",
        ),
    ],
)
def test_makes_the_trns_colour_transparent(
    color_type: int,
    depth: int,
    pixels: list[list[tuple[int, ...]]],
    key: bytes,
    expected: list[tuple[int, int, int]],
) -> None:
    data = make_png(pixels, color_type, depth, transparency=key)

    assert rgb_of(png.decode(data)) == [expected]
    assert png.decode(data, 4).get(0, 0)[3] == (0 if expected[0] == (0, 0, 0) else 255)
