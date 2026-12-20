import codecs
import re
import time
from collections.abc import Callable

import pytest
from tests.fakes.logo_files import LogoFiles

from shieldon.branding.invalid_logo import InvalidLogo
from shieldon.branding.logo import Logo, _is_svg
from shieldon.enums.logo_format import LogoFormat
from shieldon.enums.logo_problem import LogoProblem


def logo_problem(data: bytes, max_bytes: int = Logo.MAX_BYTES) -> LogoProblem | None:
    try:
        Logo.from_bytes(data, max_bytes)
    except InvalidLogo as e:
        return e.problem
    return None


@pytest.mark.parametrize(
    ("data", "found", "mime"),
    [
        pytest.param(LogoFiles.png, LogoFormat.PNG, "image/png", id="png"),
        pytest.param(LogoFiles.jpeg, LogoFormat.JPEG, "image/jpeg", id="jpeg"),
        pytest.param(LogoFiles.webp, LogoFormat.WEBP, "image/webp", id="webp"),
        pytest.param(lambda: bytes(LogoFiles.SVG), LogoFormat.SVG, "image/svg+xml", id="svg"),
        pytest.param(
            lambda: (
                codecs.BOM_UTF8
                + (
                    b'<?xml version="1.0" encoding="UTF-8"?>\n<!-- Made by hand -->\n'
                    b'<svg width="40" height="10" xmlns="http://www.w3.org/2000/svg">'
                    b"<style><![CDATA[rect{fill:#123}]]></style>"
                    b'<rect width="40" height="10"/></svg>'
                )
            ),
            LogoFormat.SVG,
            "image/svg+xml",
            id="svg with a declaration, comments, a BOM and CSS",
        ),
    ],
)
def test_accepts_png_jpeg_webp_and_svg_images_by_their_content(
    data: Callable[[], bytes], found: LogoFormat, mime: str
) -> None:
    logo = Logo.from_bytes(data())

    assert logo.format is found
    assert logo.mime_type() == mime
    assert logo.bytes == data()


@pytest.mark.parametrize(
    "data",
    [
        pytest.param(lambda: b"", id="empty"),
        pytest.param(LogoFiles.gif, id="gif"),
        pytest.param(lambda: b"<html><body><script>alert(1)</script></body></html>", id="html"),
        pytest.param(lambda: b'<?php echo "hi";', id="php"),
        pytest.param(lambda: b"\x89PNG\r\n\x1a\n", id="a png signature and nothing else"),
        pytest.param(lambda: LogoFiles.jpeg()[:20], id="a jpeg truncated after its header"),
        pytest.param(lambda: b'<svg viewBox="0 0 1 1"></svg>', id="svg without its namespace"),
        pytest.param(
            lambda: b'<html><svg xmlns="http://www.w3.org/2000/svg"></svg></html>',
            id="svg inside another element",
        ),
        pytest.param(
            lambda: b'<svg xmlns="http://www.w3.org/2000/svg"><text>\xff</text></svg>',
            id="svg that is not UTF-8",
        ),
        pytest.param(
            lambda: b'hello <svg xmlns="http://www.w3.org/2000/svg"/>', id="text that mentions svg"
        ),
    ],
)
def test_refuses_other_files_whatever_they_claim_to_be(data: Callable[[], bytes]) -> None:
    assert logo_problem(data()) is LogoProblem.UNSUPPORTED


@pytest.mark.parametrize(
    "inner",
    [
        pytest.param(b"<script>alert(1)</script>", id="script"),
        pytest.param(b'< SCRIPT href="x.js"/>', id="script with odd case and space"),
        pytest.param(b'<rect width="10" height="10" onload="alert(1)"/>', id="event handler"),
        pytest.param(b"<rect/onclick=alert(1)>", id="event handler after a slash"),
        pytest.param(
            b'<a href="JavaScript:alert(1)"><rect width="1" height="1"/></a>', id="javascript link"
        ),
        pytest.param(b'<a href="vbscript :x"/>', id="vbscript link"),
        pytest.param(
            b'<foreignObject><div xmlns="http://www.w3.org/1999/xhtml">x</div></foreignObject>',
            id="foreignObject",
        ),
        pytest.param(b'<iframe src="https://example.com"/>', id="iframe"),
        pytest.param(b'<embed src="x"/>', id="embed"),
        pytest.param(b'<object data="x"/>', id="object"),
        pytest.param(b'<handler type="application/ecmascript">x</handler>', id="handler"),
        pytest.param(b'<?xml-stylesheet href="x.css"?>', id="processing instruction"),
    ],
)
def test_refuses_an_svg_that_could_run_script_load_a_document_or_expand_entities(
    inner: bytes,
) -> None:
    svg = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">' + inner + b"</svg>"

    assert logo_problem(svg) is LogoProblem.UNSAFE_SVG


@pytest.mark.parametrize(
    "svg",
    [
        pytest.param(
            b'<?xml version="1.0"?><!DOCTYPE svg [<!ENTITY a "aaaa">]>'
            b'<svg xmlns="http://www.w3.org/2000/svg">&a;</svg>',
            id="internal subset with an entity",
        ),
        pytest.param(
            b'<?xml version="1.0" encoding="utf-8"?>\n'
            b"<!-- Generator: Adobe Illustrator 16.0.0, SVG Export Plug-In -->\n"
            b'<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" '
            b'"http://www.w3.org/Graphics/SVG/1.1/DTD/svg11.dtd">\n'
            b'<svg version="1.1" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">'
            b'<rect width="10" height="10"/></svg>',
            id="SVG 1.1 export",
        ),
        pytest.param(
            b'<svg xmlns="http://www.w3.org/2000/svg"><!ENTITY a "x"></svg>',
            id="entity inside the root",
        ),
    ],
)
def test_refuses_an_svg_with_a_document_type_as_unsafe_since_it_can_declare_entities(
    svg: bytes,
) -> None:
    assert logo_problem(svg) is LogoProblem.UNSAFE_SVG


def test_refuses_a_file_over_the_limit_before_looking_at_it() -> None:
    png = LogoFiles.png()

    assert logo_problem(png, len(png) - 1) is LogoProblem.TOO_LARGE
    assert logo_problem(png, len(png)) is None
    assert logo_problem(b"a" * (Logo.MAX_BYTES + 1)) is LogoProblem.TOO_LARGE

    message = f"The logo must be at most 10 bytes, {len(png)} given."
    with pytest.raises(InvalidLogo, match=f"^{re.escape(message)}$"):
        Logo.from_bytes(png, 10)


def test_has_a_version_that_changes_with_the_bytes() -> None:
    one = Logo.from_bytes(LogoFiles.SVG)
    two = Logo.from_bytes(LogoFiles.SVG.replace(b"#08796d", b"#175eaa"))

    assert re.fullmatch(r"[0-9a-f]{16}", one.version())
    assert one.version() == Logo.from_bytes(LogoFiles.SVG).version()
    assert two.version() != one.version()


# -- the image headers, as PHP's getimagesize() reads them --------------------


def webp(chunk: bytes) -> bytes:
    return b"RIFF\x00\x00\x00\x00WEBP" + chunk


@pytest.mark.parametrize(
    ("data", "found"),
    [
        pytest.param(
            webp(b"VP8L" + b"\x00" * 5 + b"\x01\x40\x00\x00" + b"\x00" * 5),
            LogoFormat.WEBP,
            id="lossless webp",
        ),
        pytest.param(
            webp(b"VP8X" + b"\x00" * 8 + b"\x01" + b"\x00" * 5), LogoFormat.WEBP, id="extended webp"
        ),
        pytest.param(
            b"RIF\xa6" + webp(b"VP8L" + b"\x00" * 5 + b"\x01\x40\x00\x00" + b"\x00" * 5)[4:],
            LogoFormat.WEBP,
            id="webp whose fourth byte is not F, which PHP does not check",
        ),
        pytest.param(b"RIXF" + webp(b"VP8X" + b"\x00" * 14)[4:], None, id="not riff"),
        pytest.param(webp(b"VP8 " + b"\x00" * 14), None, id="webp of no pixels"),
        pytest.param(webp(b"VP8Q" + b"\x00" * 14), None, id="webp of an unknown kind"),
        pytest.param(webp(b"WAVE" + b"\x00" * 14), None, id="riff that is not vp8"),
        pytest.param(webp(b"VP8 "), None, id="webp truncated"),
        pytest.param(b"\xff\xd8\xff\xe0\x00\x01", None, id="jpeg segment shorter than its length"),
        pytest.param(b"\xff\xd8\xff\xd9", None, id="jpeg that ends before a frame"),
        pytest.param(b"\xff\xd8\xff\xc0\x00\x11\x08\x00", None, id="jpeg frame truncated"),
        pytest.param(
            b"\xff\xd8\xff\xe0\x00\x02\x00\x00\xff\xff\xc0\x00\x11\x08\x00\x01\x00\x02\x03",
            LogoFormat.JPEG,
            id="jpeg with padding before a marker",
        ),
        pytest.param(b"\xff\xd8\xff\xe0\x00\x04\x00\x00", None, id="jpeg without a frame"),
        pytest.param(b"\xff\xd8\xff\xe0\x00\x04\x00\x00\xff", None, id="jpeg ending in fill"),
    ],
)
def test_reads_image_headers_as_php_does(data: bytes, found: LogoFormat | None) -> None:
    if found is None:
        assert logo_problem(data) is LogoProblem.UNSUPPORTED
    else:
        assert Logo.from_bytes(data).format is found


@pytest.mark.parametrize(
    "data",
    [
        pytest.param(b"<!--a-->" * 40 + b"x http://www.w3.org/2000/svg", id="comments, no svg"),
        pytest.param(
            b"<!DOCTYPE " + b" " * 100_000 + b"x http://www.w3.org/2000/svg", id="long doctype"
        ),
        pytest.param(
            b"<!DOCTYPE [" + b"] " * 50_000 + b"http://www.w3.org/2000/svg", id="open subset"
        ),
    ],
)
def test_refuses_a_prolog_that_never_reaches_svg_in_linear_time(data: bytes) -> None:
    # PHP's pattern backtracks for exponential time here; PCRE stops at its
    # backtrack limit and the file is refused as unsupported.
    started = time.perf_counter()

    assert logo_problem(data) is LogoProblem.UNSUPPORTED
    assert time.perf_counter() - started < 1.0


@pytest.mark.parametrize(
    ("data", "is_svg"),
    [
        (b'<?xml version="1.0"?>\n<svg xmlns="http://www.w3.org/2000/svg"/>', True),
        (b'<?xml ?><svg xmlns="http://www.w3.org/2000/svg"/>', True),
        (b'<?xml ><svg xmlns="http://www.w3.org/2000/svg"/>', False),
        (b'<?xml?><svg xmlns="http://www.w3.org/2000/svg"/>', False),
        (b'<?xml version="1.0"?><!-- c --> <svg xmlns="http://www.w3.org/2000/svg">', True),
        (b'<!--><svg xmlns="http://www.w3.org/2000/svg"/>', False),
        (b'<!-- open <svg xmlns="http://www.w3.org/2000/svg"/>', False),
        (b'<!DOCTYPE svg><svg xmlns="http://www.w3.org/2000/svg"/>', True),
        (b'<!DOCTYPE svg [ <!ENTITY a "]"> ] ><svg xmlns="http://www.w3.org/2000/svg"/>', True),
        (b'<!DOCTYPE svg [ <!ENTITY a "x"> <svg xmlns="http://www.w3.org/2000/svg"/>', False),
        (b'<!DOCTYPE svg <svg xmlns="http://www.w3.org/2000/svg"/>', False),
        (b'<svg\nxmlns="http://www.w3.org/2000/svg"/>', True),
        (b'<svgx xmlns="http://www.w3.org/2000/svg"/>', False),
        (b"<svg", False),
    ],
)
def test_finds_the_svg_root_after_the_prolog_as_php_does(data: bytes, is_svg: bool) -> None:
    assert _is_svg(data) is is_svg


def test_builds_only_from_checked_bytes() -> None:
    assert Logo(LogoFiles.SVG) == Logo.from_bytes(LogoFiles.SVG)

    with pytest.raises(InvalidLogo) as raised:
        Logo(b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>')
    assert raised.value.problem is LogoProblem.UNSAFE_SVG

    with pytest.raises(InvalidLogo) as raised:
        Logo(LogoFiles.SVG, max_bytes=10)
    assert raised.value.problem is LogoProblem.TOO_LARGE
