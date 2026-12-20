"""A custom logo for an admin panel."""

import builtins
import hashlib
import re
from dataclasses import dataclass
from typing import ClassVar, Final, Self, final

from shieldon.branding.invalid_logo import InvalidLogo
from shieldon.enums.logo_format import LogoFormat
from shieldon.enums.logo_problem import LogoProblem

# Anything in an SVG that can run script, load a document or expand
# entities. Matched case-insensitively against the whole file.
_UNSAFE_SVG: Final = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        rb"<\s*script\b",
        rb"<\s*(?:foreignObject|iframe|embed|object|handler|listener)\b",
        rb"[\s/\"']on[a-z]+\s*=",
        rb"(?:java|vb)script\s*:",
        rb"<!(?!--|\[CDATA\[)",
        rb"<\?(?!xml\s)",
    )
)

# The end of a document type's internal subset: "]", then ">".
_SUBSET_END: Final = re.compile(rb"\][ \t\n\r\f\v]*>")
_SPACE: Final = b" \t\n\r\f\v"
_SPACE_BYTES: Final = frozenset(bytes([b]) for b in _SPACE)
_ROOT_FOLLOWS: Final = _SPACE_BYTES | {b">"}

_BOM: Final = b"\xef\xbb\xbf"
_PNG: Final = b"\x89PNG\r\n\x1a\n"
# JPEG start-of-frame markers, which carry the image's size.
_JPEG_SOF: Final = frozenset(
    {*range(0xC0, 0xC4), *range(0xC5, 0xC8), *range(0xC9, 0xCC), 0xCD, 0xCE, 0xCF}
)


@final
@dataclass(frozen=True, slots=True, init=False)
class Logo:
    """A custom logo for an admin panel: the bytes of a PNG, JPEG, WebP or SVG image.

    Checked by their content. The file's name and the type a browser
    declared for it are never trusted, so a script renamed logo.png is
    refused and a PNG named logo.svg is kept as a PNG.

    An SVG can carry script. A panel must therefore show a logo only through
    <img>, where SVG never runs script, and serve it with its own
    Content-Type, nosniff and a sandboxing Content-Security-Policy, so that
    opening its address directly runs nothing either. Refusing SVGs with
    scripts, event handlers, declarations or embedded documents here is a
    further layer, not the guarantee.

    Build it with ``Logo.from_bytes()`` or ``Logo(data)``, which check the
    bytes alike: no Logo holds bytes that were not checked.
    """

    # 256 KB.
    MAX_BYTES: ClassVar[int] = 262_144

    format: LogoFormat
    bytes: bytes

    def __init__(self, data: builtins.bytes, max_bytes: int = MAX_BYTES) -> None:
        """Raise InvalidLogo when ``data`` is larger than ``max_bytes``, is not an image in
        one of the formats, or is an SVG that could run script.
        """
        object.__setattr__(self, "format", _check(data, max_bytes))
        object.__setattr__(self, "bytes", data)

    @classmethod
    def from_bytes(cls, data: builtins.bytes, max_bytes: int = MAX_BYTES) -> Self:
        """Raise InvalidLogo when ``data`` is larger than ``max_bytes``, is not an image in
        one of the formats, or is an SVG that could run script.
        """
        return cls(data, max_bytes)

    def mime_type(self) -> str:
        return self.format.mime_type()

    def version(self) -> str:
        """A short fingerprint of the bytes, which changes whenever the logo does.

        A URL that carries it can be cached for good.
        """
        return hashlib.sha256(self.bytes).hexdigest()[:16]


def _check(data: bytes, max_bytes: int) -> LogoFormat:
    """The format of a logo's bytes; raises InvalidLogo when they are not one."""
    if len(data) > max_bytes:
        raise InvalidLogo(
            LogoProblem.TOO_LARGE,
            f"The logo must be at most {max_bytes} bytes, {len(data)} given.",
        )

    found = _raster(data) or (LogoFormat.SVG if _is_svg(data) else None)

    if found is None:
        raise InvalidLogo(
            LogoProblem.UNSUPPORTED, "The logo must be a PNG, JPEG, WebP or SVG image."
        )

    if found is LogoFormat.SVG and any(p.search(data) for p in _UNSAFE_SVG):
        raise InvalidLogo(
            LogoProblem.UNSAFE_SVG,
            "The SVG logo must not contain scripts, event handlers, declarations "
            "or embedded documents.",
        )

    return found


def _raster(data: bytes) -> LogoFormat | None:
    """The raster format found in the bytes, if any, as PHP's getimagesize() reads it.

    The image must say it is at least one pixel wide and high.
    """
    if data.startswith(b"\xff\xd8\xff"):
        size, found = _jpeg_size(data), LogoFormat.JPEG
    elif data.startswith(_PNG):
        size, found = _png_size(data), LogoFormat.PNG
    elif data[:3] == b"RIF" and data[8:12] == b"WEBP":  # PHP checks three bytes of "RIFF"
        size, found = _webp_size(data), LogoFormat.WEBP
    else:
        return None

    if size is None or size[0] < 1 or size[1] < 1:
        return None
    return found


def _png_size(data: bytes) -> tuple[int, int] | None:
    # The IHDR chunk: length and type (8 bytes), then width and height.
    header = data[16:25]
    if len(header) < 9:
        return None
    return int.from_bytes(header[0:4]), int.from_bytes(header[4:8])


def _jpeg_size(data: bytes) -> tuple[int, int] | None:
    """The size in the first start-of-frame segment, walking the markers after SOI."""
    position = 2
    length = len(data)

    while position < length:
        # Skip to the next marker, and over any fill bytes before its code.
        while position < length and data[position] != 0xFF:
            position += 1
        while position < length and data[position] == 0xFF:
            position += 1
        if position >= length:
            return None

        marker = data[position]
        position += 1

        if marker in _JPEG_SOF:
            segment = data[position + 3 : position + 7]
            if len(segment) < 4:
                return None
            return int.from_bytes(segment[2:4]), int.from_bytes(segment[0:2])
        if marker in {0xD9, 0xDA}:  # end of image, start of scan: no frame header first
            return None
        segment_length = int.from_bytes(data[position : position + 2])
        if segment_length < 2:
            return None
        position += segment_length

    return None


def _webp_size(data: bytes) -> tuple[int, int] | None:
    chunk = data[12:30]
    if len(chunk) < 18 or chunk[:3] != b"VP8":
        return None

    match chunk[3:4]:
        case b" ":
            return chunk[14] + ((chunk[15] & 0x3F) << 8), chunk[16] + ((chunk[17] & 0x3F) << 8)
        case b"L":
            width = chunk[9] + ((chunk[10] & 0x3F) << 8) + 1
            height = (chunk[10] >> 6) + (chunk[11] << 2) + ((chunk[12] & 0xF) << 10) + 1
            return width, height
        case b"X":
            width = chunk[12] + (chunk[13] << 8) + (chunk[14] << 16) + 1
            height = chunk[15] + (chunk[16] << 8) + (chunk[17] << 16) + 1
            return width, height
        case _:
            return None


def _is_svg(data: bytes) -> bool:
    """UTF-8 text whose root element is an <svg> in the SVG namespace.

    After an optional XML declaration, comments and document type. A
    document type (SVG 1.1 exports carry one) still makes it an SVG, so that
    it is refused as unsafe, for the right reason, rather than as not an SVG
    at all.
    """
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False

    text = data.removeprefix(_BOM)

    return _svg_root(text) and b"http://www.w3.org/2000/svg" in text


def _svg_root(text: bytes) -> bool:
    """Whether ``<svg`` is the first element, after the prolog.

    After optional white space, an XML declaration, then comments and
    document types, as PHP's pattern reads them. PHP matches a regular
    expression, which backtracks for exponential time over a run of
    comments that no ``<svg`` follows (PCRE gives up at its backtrack limit,
    so PHP refuses the file). The prolog is walked here one item at a time
    instead, each ending at its first possible end, in linear time.
    """
    i = _skip_space(text, 0)

    if text.startswith(b"<?xml", i) and text[i + 5 : i + 6] in _SPACE_BYTES:
        end = text.find(b">", i + 6)
        if end < i + 7 or text[end - 1] != ord("?"):
            return False
        i = _skip_space(text, end + 1)

    while True:
        if text.startswith(b"<!--", i):
            end = text.find(b"-->", i + 4)
            if end < 0:
                return False
            i = _skip_space(text, end + 3)
        elif text.startswith(b"<!DOCTYPE", i):
            end = _doctype_end(text, i + 9)
            if end < 0:
                return False
            i = _skip_space(text, end)
        else:
            return text.startswith(b"<svg", i) and text[i + 4 : i + 5] in _ROOT_FOLLOWS


def _doctype_end(text: bytes, start: int) -> int:
    """Where a document type that starts its body at ``start`` ends (after its ">"), or -1."""
    end = start
    while end < len(text) and text[end] not in b">[":
        end += 1

    if end == len(text):
        return -1
    if text[end] == ord(">"):
        return end + 1

    subset = _SUBSET_END.search(text, end + 1)
    return -1 if subset is None else subset.end()


def _skip_space(text: bytes, i: int) -> int:
    while i < len(text) and text[i] in _SPACE:
        i += 1
    return i
