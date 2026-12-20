"""A small raster to draw the CAPTCHA pictures on, in place of GD."""

import math
from collections.abc import Sequence
from typing import final


def blend_table(color: int, opacity: float) -> bytes:
    """For one channel: what each value becomes under ``color`` laid on at ``opacity`` (0 to 1)."""
    keep = 1.0 - opacity
    return bytes(min(255, int(color * opacity + value * keep + 0.5)) for value in range(256))


@final
class Canvas:
    """A raster of 8-bit channels: RGB (3) or RGBA (4), rows top to bottom.

    Only what the CAPTCHAs draw: pixels, filled rectangles and spans,
    translucent spans, thick lines and bilinear resampling. Coordinates
    outside the canvas are clipped, as GD clips them.
    """

    __slots__ = ("channels", "height", "pixels", "width")

    def __init__(self, width: int, height: int, channels: int = 3) -> None:
        """A canvas of zeros: black, or transparent black with an alpha channel."""
        if width < 1 or height < 1 or channels not in {3, 4}:
            msg = (
                f"A canvas must be at least 1x1 with 3 or 4 channels: {width}x{height}x{channels}."
            )
            raise ValueError(msg)
        self.width = width
        self.height = height
        self.channels = channels
        self.pixels = bytearray(width * height * channels)

    def get(self, x: int, y: int) -> tuple[int, ...]:
        """The channels of the pixel at (x, y), which must be on the canvas."""
        start = (y * self.width + x) * self.channels
        return tuple(self.pixels[start : start + self.channels])

    def set(self, x: int, y: int, color: Sequence[int]) -> None:
        """Paint the pixel at (x, y) with ``color`` (one value per channel); clipped."""
        if 0 <= x < self.width and 0 <= y < self.height:
            start = (y * self.width + x) * self.channels
            self.pixels[start : start + self.channels] = bytes(color)

    def fill(self, x0: int, y0: int, x1: int, y1: int, color: Sequence[int]) -> None:
        """Paint the rectangle from (x0, y0) to (x1, y1), both included; clipped."""
        x0, x1 = max(0, min(x0, x1)), min(self.width - 1, max(x0, x1))
        y0, y1 = max(0, min(y0, y1)), min(self.height - 1, max(y0, y1))
        if x0 > x1 or y0 > y1:
            return
        row = bytes(color) * (x1 - x0 + 1)
        stride = self.width * self.channels
        for y in range(y0, y1 + 1):
            start = y * stride + x0 * self.channels
            self.pixels[start : start + len(row)] = row

    def blend_span(self, y: int, x0: int, x1: int, tables: Sequence[bytes]) -> None:
        """Lay a colour on pixels x0 to x1 (included) of row y: a ``blend_table()`` per channel."""
        x0, x1 = max(0, x0), min(self.width - 1, x1)
        if not 0 <= y < self.height or x0 > x1:
            return
        base = y * self.width * self.channels
        for channel, table in enumerate(tables):
            start = base + x0 * self.channels + channel
            end = base + x1 * self.channels + channel + 1
            self.pixels[start : end : self.channels] = self.pixels[
                start : end : self.channels
            ].translate(table)

    def blend(self, x: int, y: int, color: Sequence[int], opacity: float) -> None:
        """Lay ``color`` (RGB) on the pixel at (x, y) at ``opacity`` (0 to 1); clipped."""
        if 0 <= x < self.width and 0 <= y < self.height:
            start = (y * self.width + x) * self.channels
            keep = 1.0 - opacity
            for k in range(3):
                value = self.pixels[start + k]
                self.pixels[start + k] = min(255, int(color[k] * opacity + value * keep + 0.5))

    def line(
        self, x0: int, y0: int, x1: int, y1: int, color: Sequence[int], thickness: int
    ) -> None:
        """A line from (x0, y0) to (x1, y1), ``thickness`` pixels across (down or right)."""
        dx, dy = abs(x1 - x0), -abs(y1 - y0)
        sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
        steep = -dy > dx
        error = dx + dy
        while True:
            for offset in range(thickness):
                if steep:
                    self.set(x0 + offset, y0, color)
                else:
                    self.set(x0, y0 + offset, color)
            if x0 == x1 and y0 == y1:
                return
            double = 2 * error
            if double >= dy:
                error += dy
                x0 += sx
            if double <= dx:
                error += dx
                y0 += sy

    def resampled(
        self,
        source: tuple[int, int, int, int],
        width: int,
        height: int,
    ) -> "Canvas":
        """The region ``source`` (x, y, width, height) scaled to ``width`` x ``height``, bilinear.

        Only an RGB canvas is resampled; raise ValueError for one with alpha.
        """
        if self.channels != 3:
            msg = "Only an RGB canvas can be resampled."
            raise ValueError(msg)
        sx, sy, sw, sh = source

        out = Canvas(width, height)
        columns = [_sample(sx, sw, width, i, self.width) for i in range(width)]
        stride = self.width * 3
        pixels = self.pixels
        target = out.pixels
        at = 0

        for j in range(height):
            top, bottom, fy = _sample(sy, sh, height, j, self.height)
            upper = pixels[top * stride : (top + 1) * stride]
            lower = pixels[bottom * stride : (bottom + 1) * stride]
            gy = 1.0 - fy
            for left, right, fx in columns:
                gx = 1.0 - fx
                a, b = left * 3, right * 3
                for k in range(3):
                    target[at] = int(
                        (upper[a + k] * gx + upper[b + k] * fx) * gy
                        + (lower[a + k] * gx + lower[b + k] * fx) * fy
                        + 0.5
                    )
                    at += 1

        return out


def _sample(start: int, span: int, size: int, index: int, limit: int) -> tuple[int, int, float]:
    """The two source pixels a target pixel falls between, and the weight of the second."""
    position = start + (index + 0.5) * span / size - 0.5
    position = min(max(position, float(start)), float(start + span - 1))
    low = math.floor(position)
    high = min(low + 1, start + span - 1, limit - 1)
    return low, high, position - low
