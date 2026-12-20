"""PNG encoding and decoding on ``zlib`` and ``struct``, in place of GD."""

import struct
import zlib
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Final, final

from shieldon.imaging.canvas import Canvas

SIGNATURE: Final = b"\x89PNG\r\n\x1a\n"

# Colour type: (channels, bit depths allowed).
_TYPES: Final = {
    0: (1, (1, 2, 4, 8, 16)),
    2: (3, (8, 16)),
    3: (1, (1, 2, 4, 8)),
    4: (2, (8, 16)),
    6: (4, (8, 16)),
}

# Adam7: (x start, y start, x step, y step) of each pass.
_PASSES: Final = (
    (0, 0, 8, 8),
    (4, 0, 8, 8),
    (0, 4, 4, 8),
    (2, 0, 4, 4),
    (0, 2, 2, 4),
    (1, 0, 2, 2),
    (0, 1, 1, 2),
)


class InvalidPng(ValueError):
    """The bytes are not a PNG this decoder reads."""


@final
@dataclass(frozen=True, slots=True)
class PngHeader:
    """What a PNG's IHDR says."""

    width: int
    height: int
    bit_depth: int
    color_type: int
    interlaced: bool


def _chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def encode(canvas: Canvas, level: int = 6) -> bytes:
    """``canvas`` as a true-colour PNG (RGB, or RGBA with its alpha), filter "none" on every row."""
    stride = canvas.width * canvas.channels
    raw = b"".join(
        b"\x00" + canvas.pixels[y * stride : (y + 1) * stride] for y in range(canvas.height)
    )
    color_type = 2 if canvas.channels == 3 else 6
    header = struct.pack(">IIBBBBB", canvas.width, canvas.height, 8, color_type, 0, 0, 0)
    return (
        SIGNATURE
        + _chunk(b"IHDR", header)
        + _chunk(b"IDAT", zlib.compress(raw, level))
        + _chunk(b"IEND", b"")
    )


def encode_palette(
    width: int, height: int, palette: Sequence[tuple[int, int, int]], indices: bytes, level: int = 6
) -> bytes:
    """A PNG of up to 256 colours: ``indices`` holds one palette index per pixel, row by row."""
    raw = b"".join(b"\x00" + indices[y * width : (y + 1) * width] for y in range(height))
    header = struct.pack(">IIBBBBB", width, height, 8, 3, 0, 0, 0)
    return (
        SIGNATURE
        + _chunk(b"IHDR", header)
        + _chunk(b"PLTE", b"".join(bytes(color) for color in palette))
        + _chunk(b"IDAT", zlib.compress(raw, level))
        + _chunk(b"IEND", b"")
    )


def header(data: bytes) -> PngHeader | None:
    """The IHDR of a PNG, from its first 33 bytes, or None when it is not a PNG this module reads.

    As ``getimagesize()``, only the header is looked at: nothing is
    decompressed.
    """
    if len(data) < 33 or not data.startswith(SIGNATURE) or data[12:16] != b"IHDR":
        return None
    length = struct.unpack(">I", data[8:12])[0]
    width, height, depth, color, compression, filtering, interlace = struct.unpack(
        ">IIBBBBB", data[16:29]
    )
    kind = _TYPES.get(color)
    if (
        length != 13
        or width < 1
        or height < 1
        or kind is None
        or depth not in kind[1]
        or compression != 0
        or filtering != 0
        or interlace not in {0, 1}
    ):
        return None
    return PngHeader(width, height, depth, color, interlace == 1)


def decode(data: bytes, channels: int = 3) -> Canvas:
    """A PNG as an RGB canvas (transparency laid over black), or RGBA with ``channels=4``.

    Every colour type, bit depth and Adam7 interlacing is read; 16-bit
    samples keep their high byte. A tRNS chunk is honoured: palette alphas,
    and the one grey or RGB colour it makes fully transparent. Decoding is
    pure Python, about 0.6 s a megapixel. Raise ``InvalidPng`` when the file is
    truncated, corrupt or not a PNG.
    """
    info = header(data)
    if info is None:
        msg = "Not a PNG file."
        raise InvalidPng(msg)

    palette, transparency, compressed = _chunks(data)
    bits = _TYPES[info.color_type][0] * info.bit_depth
    expected = sum(h * (1 + (w * bits + 7) // 8) for w, h in _pass_sizes(info) if w and h)
    raw = _inflate(compressed, expected)

    if info.color_type == 3 and (len(palette) < 3 or len(palette) % 3):
        msg = "The PNG file has no usable palette."
        raise InvalidPng(msg)

    out = Canvas(info.width, info.height, channels)
    at = 0
    for (pass_width, pass_height), (x0, y0, dx, dy) in zip(
        _pass_sizes(info), _PASSES if info.interlaced else ((0, 0, 1, 1),), strict=True
    ):
        if not pass_width or not pass_height:
            continue
        row_bytes = (pass_width * bits + 7) // 8
        rows = _unfilter(raw[at:], pass_height, row_bytes, max(1, bits // 8))
        at += pass_height * (1 + row_bytes)
        for j, row in enumerate(rows):
            line = _samples(row, pass_width, info, palette, transparency, channels)
            if not info.interlaced:
                out.pixels[j * pass_width * channels : (j + 1) * pass_width * channels] = line
                continue
            for i in range(pass_width):
                out.set(x0 + i * dx, y0 + j * dy, line[i * channels : (i + 1) * channels])
    return out


def _chunks(data: bytes) -> tuple[bytes, bytes, bytes]:
    """The palette, the tRNS data and the joined IDAT data, every CRC checked, up to IEND."""
    palette = b""
    transparency = b""
    compressed = bytearray()
    at = 8
    while True:
        length = struct.unpack(">I", data[at : at + 4].rjust(4, b"\x00"))[0]
        kind = data[at + 4 : at + 8]
        body = data[at + 8 : at + 8 + length]
        crc = data[at + 8 + length : at + 12 + length]
        if len(kind) != 4 or len(body) != length or len(crc) != 4:
            msg = "The PNG file is truncated."
            raise InvalidPng(msg)
        if struct.unpack(">I", crc)[0] != zlib.crc32(kind + body):
            msg = "The PNG file is corrupt."
            raise InvalidPng(msg)
        if kind == b"IEND":
            return palette, transparency, bytes(compressed)
        if kind == b"PLTE":
            palette = body
        elif kind == b"tRNS":
            transparency = body
        elif kind == b"IDAT":
            compressed += body
        at += 12 + length


def _inflate(compressed: bytes, expected: int) -> bytes:
    """The filtered rows, at most one byte more than ``expected``, so no zip bomb is unpacked."""
    try:
        raw = zlib.decompressobj().decompress(compressed, expected + 1)
    except zlib.error as error:
        msg = "The PNG file is corrupt."
        raise InvalidPng(msg) from error
    if len(raw) < expected:
        msg = "The PNG file is truncated."
        raise InvalidPng(msg)
    return raw


def _pass_sizes(info: PngHeader) -> list[tuple[int, int]]:
    if not info.interlaced:
        return [(info.width, info.height)]
    return [
        (
            max(0, (info.width - x0 + dx - 1) // dx),
            max(0, (info.height - y0 + dy - 1) // dy),
        )
        for x0, y0, dx, dy in _PASSES
    ]


def _unfilter(raw: bytes, count: int, row_bytes: int, bpp: int) -> list[bytearray]:
    rows: list[bytearray] = []
    previous = bytearray(row_bytes)
    for j in range(count):
        start = j * (1 + row_bytes)
        kind = raw[start]
        row = bytearray(raw[start + 1 : start + 1 + row_bytes])
        if kind == 1:
            for i in range(bpp, row_bytes):
                row[i] = (row[i] + row[i - bpp]) & 0xFF
        elif kind == 2:
            row = _add_bytes(row, previous)
        elif kind == 3:
            for i in range(row_bytes):
                left = row[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + ((left + previous[i]) >> 1)) & 0xFF
        elif kind == 4:
            for i in range(row_bytes):
                left = row[i - bpp] if i >= bpp else 0
                corner = previous[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + _paeth(left, previous[i], corner)) & 0xFF
        elif kind != 0:
            msg = "The PNG file is corrupt."
            raise InvalidPng(msg)
        rows.append(row)
        previous = row
    return rows


def _add_bytes(row: bytearray, previous: bytearray) -> bytearray:
    """Each byte of ``row`` plus the byte above it, modulo 256, in one big-integer sum."""
    size = len(row)
    low, high = int.from_bytes(b"\x7f" * size), int.from_bytes(b"\x80" * size)
    a, b = int.from_bytes(row), int.from_bytes(previous)
    return bytearray((((a & low) + (b & low)) ^ ((a ^ b) & high)).to_bytes(size))


def _paeth(left: int, up: int, corner: int) -> int:
    estimate = left + up - corner
    to_left, to_up, to_corner = abs(estimate - left), abs(estimate - up), abs(estimate - corner)
    if to_left <= to_up and to_left <= to_corner:
        return left
    return up if to_up <= to_corner else corner


def _samples(
    row: bytes | bytearray,
    width: int,
    info: PngHeader,
    palette: bytes,
    transparency: bytes,
    channels: int,
) -> bytes:
    """A row of samples as RGB or RGBA bytes."""
    if (
        info.bit_depth == 8
        and info.color_type == (2 if channels == 3 else 6)
        and not (info.color_type == 2 and transparency)
    ):
        return bytes(row)
    colors = _colors(row, width, info, palette, transparency)
    if channels == 4:
        return b"".join(bytes(color) for color in colors)
    return b"".join(
        bytes(((r * a + 127) // 255, (g * a + 127) // 255, (b * a + 127) // 255))
        for r, g, b, a in colors
    )


# Samples to RGBA, by colour type.
_CONVERT: Final[dict[int, Callable[[tuple[int, ...]], tuple[int, int, int, int]]]] = {
    0: lambda p: (p[0], p[0], p[0], 255),
    2: lambda p: (p[0], p[1], p[2], 255),
    4: lambda p: (p[0], p[0], p[0], p[1]),
    6: lambda p: (p[0], p[1], p[2], p[3]),
}


def _colors(
    row: bytes | bytearray, width: int, info: PngHeader, palette: bytes, transparency: bytes
) -> list[tuple[int, int, int, int]]:
    depth = info.bit_depth
    channels = _TYPES[info.color_type][0]
    pixels: list[tuple[int, ...]]

    if depth < 8:
        top = (1 << depth) - 1
        raw: list[tuple[int, ...]] = [
            ((row[(i * depth) >> 3] >> (8 - depth - (i * depth) % 8)) & top,) for i in range(width)
        ]
        scale = 1 if info.color_type == 3 else 255 // top
        pixels = [(sample[0] * scale,) for sample in raw]
    elif depth == 8:
        raw = pixels = [tuple(row[i * channels : (i + 1) * channels]) for i in range(width)]
    else:
        # 16-bit samples keep their high byte; the transparent colour is
        # matched on the whole sample.
        values = row[::2]
        pixels = [tuple(values[i * channels : (i + 1) * channels]) for i in range(width)]
        raw = [
            tuple(struct.unpack_from(f">{channels}H", row, i * channels * 2)) for i in range(width)
        ]

    if info.color_type == 3:
        return [_entry(palette, transparency, pixel[0]) for pixel in pixels]

    convert = _CONVERT[info.color_type]
    colors = [convert(pixel) for pixel in pixels]

    key = _transparent(info.color_type, transparency)
    if key is None:
        return colors
    return [
        (color[0], color[1], color[2], 0) if sample == key else color
        for color, sample in zip(colors, raw, strict=True)
    ]


def _transparent(color_type: int, transparency: bytes) -> tuple[int, ...] | None:
    """The grey or RGB sample tRNS makes fully transparent, if any."""
    count = {0: 1, 2: 3}.get(color_type, 0)
    if not count or len(transparency) < 2 * count:
        return None
    return struct.unpack_from(f">{count}H", transparency)


def _entry(palette: bytes, transparency: bytes, index: int) -> tuple[int, int, int, int]:
    if index * 3 + 3 > len(palette):
        msg = "The PNG file has a pixel outside its palette."
        raise InvalidPng(msg)
    alpha = transparency[index] if index < len(transparency) else 255
    return palette[index * 3], palette[index * 3 + 1], palette[index * 3 + 2], alpha
