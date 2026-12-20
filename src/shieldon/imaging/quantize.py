"""Down to 256 colours, as GD's ``imagetruecolortopalette()``, by median cut."""

from collections import Counter
from typing import Final

from shieldon.imaging.canvas import Canvas

MAX_COLORS: Final = 256

type _Box = list[tuple[tuple[int, int, int], int]]


def quantize(canvas: Canvas) -> tuple[list[tuple[int, int, int]], bytes]:
    """The palette of at most 256 colours and one palette index per pixel of an RGB canvas.

    A picture of 256 colours or fewer keeps them exactly; a larger one is
    cut by median cut (the box with the widest channel range split at its
    weighted median) and each box becomes its weighted mean colour. No
    dithering, as ``imagetruecolortopalette($image, false, 256)``.
    """
    pixels = canvas.pixels
    colors = list(zip(pixels[0::3], pixels[1::3], pixels[2::3], strict=True))
    counts = Counter(colors)

    boxes: list[_Box] = [list(counts.items())]
    spreads = [_spread(boxes[0])]
    while len(boxes) < MAX_COLORS:
        widest = max(range(len(boxes)), key=lambda i: spreads[i][0])
        spread, channel = spreads[widest]
        if spread == 0:
            break
        box = sorted(boxes[widest], key=lambda entry: entry[0][channel])
        half, seen, cut = sum(count for _, count in box) / 2, 0, 1
        for index, (_, count) in enumerate(box[:-1]):
            seen += count
            cut = index + 1
            if seen >= half:
                break
        boxes[widest : widest + 1] = [box[:cut], box[cut:]]
        spreads[widest : widest + 1] = [_spread(box[:cut]), _spread(box[cut:])]

    palette: list[tuple[int, int, int]] = []
    index_of: dict[tuple[int, int, int], int] = {}
    for number, box in enumerate(boxes):
        total = sum(count for _, count in box)
        palette.append(
            (
                (sum(c[0] * n for c, n in box) + total // 2) // total,
                (sum(c[1] * n for c, n in box) + total // 2) // total,
                (sum(c[2] * n for c, n in box) + total // 2) // total,
            )
        )
        for color, _ in box:
            index_of[color] = number

    return palette, bytes(map(index_of.__getitem__, colors))


def _spread(box: _Box) -> tuple[int, int]:
    """The widest range of one channel in a box, and that channel."""
    ranges = [
        max(color[k] for color, _ in box) - min(color[k] for color, _ in box) for k in range(3)
    ]
    widest = max(range(3), key=ranges.__getitem__)
    return ranges[widest], widest
