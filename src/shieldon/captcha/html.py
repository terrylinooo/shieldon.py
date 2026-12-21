"""Escaping for the HTML fragments the CAPTCHA drivers render (internal)."""

import re
import threading
from importlib import resources
from importlib.resources.abc import Traversable
from pathlib import Path
from typing import ClassVar, Final, final

from shieldon.captcha.form_options import FormOptions

# The package's files, read through importlib so a zipped install reads them too.
_HERE: Final = resources.files("shieldon.captcha")

# PCRE's \s without /u: ASCII white space only.
_LEADING_COMMENT: Final = re.compile(r"\A[ \t\n\x0b\f\r]*/\*.*?\*/[ \t\n\x0b\f\r]*", re.DOTALL)
_MARKERS: Final = re.compile(r"/\* shieldon:(lib|driver) \*/")
_SCRIPT_END: Final = re.compile(r"</script", re.IGNORECASE | re.ASCII)

_ESCAPES: Final = str.maketrans(
    {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&apos;"},
)
_SURROGATES: Final = re.compile("[\ud800-\udfff]")

# json_encode() with JSON_HEX_TAG | JSON_HEX_AMP | JSON_HEX_APOS | JSON_HEX_QUOT,
# slashes escaped and every character outside ASCII as \uXXXX.
_JS_ESCAPES: Final = {
    '"': "\\u0022",
    "\\": "\\\\",
    "/": "\\/",
    "<": "\\u003C",
    ">": "\\u003E",
    "&": "\\u0026",
    "'": "\\u0027",
    "\b": "\\b",
    "\f": "\\f",
    "\n": "\\n",
    "\r": "\\r",
    "\t": "\\t",
}


@final
class Html:
    """Escaping for the HTML fragments the CAPTCHA drivers render.

    Internal to the drivers; its methods are static, as in PHP.
    """

    # The template of the inlined <script>.
    INLINE: Final = _HERE / "scripts" / "inline.js"

    # The code every driver script shares.
    LIB: Final = _HERE / "scripts" / "challenge-form.js"

    # The driver scripts read so far, by path.
    _scripts: ClassVar[dict[str, str]] = {}
    _lock: ClassVar = threading.Lock()

    @staticmethod
    def escape(value: str) -> str:
        """``htmlspecialchars(ENT_QUOTES | ENT_SUBSTITUTE | ENT_HTML5)``.

        A text that cannot be UTF-8 (a lone surrogate) has it replaced with
        U+FFFD, as ``ENT_SUBSTITUTE`` replaces invalid bytes.
        """
        return _SURROGATES.sub("�", value).translate(_ESCAPES)

    @staticmethod
    def nonce(nonce: str | None) -> str:
        """A nonce attribute with a leading space, or nothing."""
        return "" if nonce is None or nonce == "" else f' nonce="{Html.escape(nonce)}"'

    @staticmethod
    def js(value: str) -> str:
        """A JavaScript string literal that is safe inside a ``<script>`` element.

        Raise ValueError for a text that cannot be UTF-8, as ``json_encode()``
        refuses malformed UTF-8.
        """
        if _SURROGATES.search(value):
            msg = "Malformed UTF-8 characters, possibly incorrectly encoded"
            raise ValueError(msg)

        out = ['"']
        for char in value:
            code = ord(char)
            if char in _JS_ESCAPES:
                out.append(_JS_ESCAPES[char])
            elif code < 0x20:
                out.append(f"\\u{code:04x}")
            elif code < 0x80:
                out.append(char)
            elif code > 0xFFFF:
                code -= 0x10000
                out.append(f"\\u{0xD800 + (code >> 10):04x}\\u{0xDC00 + (code & 0x3FF):04x}")
            else:
                out.append(f"\\u{code:04x}")
        out.append('"')
        return "".join(out)

    @staticmethod
    def script(file: str | Path | Traversable, nonce: str | None) -> str:
        """A driver's browser script, inlined in a ``<script>`` with the page's nonce.

        No file for the browser to fetch, nothing for a CSP to allow beyond
        the nonce, and no global names. ``file`` sets
        ``module.exports.start(element, lib)``. ``scripts/inline.js`` puts it
        and the shared ``scripts/challenge-form.js`` (lib) in module scopes
        of their own and calls ``start()`` with the element just before the
        ``<script>``, once the page is parsed; render the driver's container
        right before this. Each file is read once per process, without its
        leading comment.

        Raise RuntimeError when a file cannot be read, ValueError when a file
        could end the ``<script>`` element early.
        """
        parts = {
            "lib": Html._read(Html.LIB),
            "driver": Html._read(Path(file) if isinstance(file, str) else file),
        }
        # One pass over the template: a marker inside a driver is left alone.
        source = _MARKERS.sub(lambda match: parts[match.group(1)], Html._read(Html.INLINE))

        return f"<script{Html.nonce(nonce)}>{source}</script>"

    @staticmethod
    def noscript(options: FormOptions) -> str:
        """The shared message for a visitor with JavaScript off."""
        text = options.text(
            "noscript", "This check needs JavaScript. Please turn it on and reload the page."
        )
        return f"<noscript><p>{Html.escape(text)}</p></noscript>"

    @staticmethod
    def _read(file: Path | Traversable) -> str:
        key = str(file)
        cached = Html._scripts.get(key)
        if cached is not None:
            return cached

        try:
            source = file.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as error:
            msg = f'The CAPTCHA script "{file}" cannot be read.'
            raise RuntimeError(msg) from error

        # The leading comment explains the file to its readers, not to the
        # browser: about 1.5 KB less on every challenge page.
        source = _LEADING_COMMENT.sub("", source, count=1)

        # Inside <script>, the HTML parser ends the element at "</script" and
        # treats "<!--" specially; neither belongs in a driver script.
        if _SCRIPT_END.search(source) or "<!--" in source:
            msg = f'The CAPTCHA script "{file}" must not contain "</script" or "<!--".'
            raise ValueError(msg)

        with Html._lock:
            return Html._scripts.setdefault(key, source)
