"""HtmlTest.php: the inlined driver scripts, and the escaping helpers."""

import re
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

import shieldon
from shieldon.captcha.form_options import FormOptions
from shieldon.captcha.html import Html


def captcha_script(tmp_path: Path, source: str) -> Path:
    """A driver script in a temporary file."""
    file = tmp_path / "shieldon-script.js"
    file.write_text(source, encoding="utf-8")
    return file


def test_inlines_a_driver_script_after_the_shared_one_and_starts_it_once_the_page_is_parsed(
    tmp_path: Path,
) -> None:
    file = captcha_script(tmp_path, "module.exports = { start: function (element, lib) {} };")
    html = Html.script(file, 'n"0')
    lib = Html.LIB.read_text(encoding="utf-8")
    # Without its leading comment.
    lib = lib[lib.index("'use strict';") :]

    assert html.startswith('<script nonce="n&quot;0">(function (shieldonElement) {')
    assert html.endswith("})(document.currentScript.previousElementSibling);\n</script>")
    assert f"var shieldonLib = (function (module) {{\n    {lib}\n    return module.exports;" in html
    assert (
        "var shieldonDriver = (function (module) {\n"
        "    module.exports = { start: function (element, lib) {} };\n"
        "    return module.exports;"
    ) in html
    assert (
        "document.addEventListener('DOMContentLoaded', function () "
        "{ shieldonDriver.start(shieldonElement, shieldonLib); });"
    ) in html
    assert "shieldon:lib" not in html
    assert "shieldon:driver" not in html
    assert Html.script(file, None).startswith("<script>(function")
    assert Html.script(file, "").startswith("<script>(function")


def test_leaves_out_the_leading_comment_of_each_script_and_only_that_one(tmp_path: Path) -> None:
    file = captcha_script(
        tmp_path,
        "\n/*\n * What this file does.\n */\n'use strict';\n"
        "/* a later comment */\nmodule.exports = {};\n",
    )
    html = Html.script(file, None)

    assert (
        "var shieldonDriver = (function (module) {\n"
        "    'use strict';\n/* a later comment */\nmodule.exports = {};\n"
    ) in html
    assert "What this file does." not in html
    assert "The <script> Html::script() renders" not in html
    assert "Shieldon CAPTCHA scripts: the shared part." not in html


def test_checks_only_what_goes_into_the_page(tmp_path: Path) -> None:
    # The leading comment is left out, so what it says cannot end the element.
    file = captcha_script(tmp_path, "/* An example: </script> */\nmodule.exports = {};")

    assert "An example" not in Html.script(file, None)


def test_leaves_marker_comments_inside_a_driver_script_alone(tmp_path: Path) -> None:
    file = captcha_script(tmp_path, 'var marker = "/* shieldon:lib */";')

    assert 'var marker = "/* shieldon:lib */";' in Html.script(file, None)


def test_reads_each_script_once_per_process(tmp_path: Path) -> None:
    file = captcha_script(tmp_path, "module.exports = { start: function () {} };")
    first = Html.script(file, None)
    file.write_text("changed", encoding="utf-8")

    assert Html.script(file, None) == first


def test_refuses_a_script_that_is_missing(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match=r"cannot be read\.$"):
        Html.script(tmp_path / "shieldon-no-such-script.js", None)


def test_refuses_a_script_that_is_not_utf8(tmp_path: Path) -> None:
    file = tmp_path / "latin1.js"
    file.write_bytes(b"var caf\xe9;")

    with pytest.raises(RuntimeError, match=r"cannot be read\.$"):
        Html.script(file, None)


@pytest.mark.parametrize(
    "source",
    [
        pytest.param('var html = "</SCRIPT>";', id="closing tag"),
        pytest.param('var html = "<!--";', id="comment opener"),
        pytest.param("/* fine */\nvar html = '</script>';", id="after the leading comment"),
    ],
)
def test_refuses_a_script_that_could_end_the_element_early(tmp_path: Path, source: str) -> None:
    file = captcha_script(tmp_path, source)

    with pytest.raises(ValueError, match=re.escape('must not contain "</script" or "<!--".')):
        Html.script(file, None)


def test_escapes_html_as_htmlspecialchars_with_ent_quotes_and_ent_html5() -> None:
    assert Html.escape("<a href=\"x\">'&'</a>") == (
        "&lt;a href=&quot;x&quot;&gt;&apos;&amp;&apos;&lt;/a&gt;"
    )
    # ENT_SUBSTITUTE: what cannot be UTF-8 becomes U+FFFD.
    assert Html.escape("a\udcffb") == "a�b"


def test_writes_javascript_literals_as_json_encode_with_the_hex_flags() -> None:
    assert Html.js("</script>") == '"\\u003C\\/script\\u003E"'
    assert Html.js("a&b'c\"d\\e") == '"a\\u0026b\\u0027c\\u0022d\\\\e"'
    assert Html.js("\b\f\n\r\t\x01\x7f") == '"\\b\\f\\n\\r\\t\\u0001\x7f"'
    assert Html.js("é中😀") == '"\\u00e9\\u4e2d\\ud83d\\ude00"'


def test_refuses_a_javascript_literal_that_cannot_be_utf8() -> None:
    with pytest.raises(ValueError, match="Malformed UTF-8"):
        Html.js("\ud800")


def test_renders_the_noscript_note_in_the_visitor_language() -> None:
    assert Html.noscript(FormOptions()) == (
        "<noscript><p>This check needs JavaScript. Please turn it on and reload the page."
        "</p></noscript>"
    )
    assert Html.noscript(FormOptions(text={"noscript": "<請開啟>"})) == (
        "<noscript><p>&lt;請開啟&gt;</p></noscript>"
    )


def test_reads_the_shipped_scripts_and_styles_from_a_zipped_package(tmp_path: Path) -> None:
    # zipimport has no files on disk: the assets are read through importlib.resources.
    package = Path(shieldon.__file__).parent
    archive = tmp_path / "shieldon.zip"

    with zipfile.ZipFile(archive, "w") as zipped:
        for file in package.rglob("*"):
            if file.is_file() and "__pycache__" not in file.parts:
                zipped.write(file, file.relative_to(package.parent).as_posix())

    code = """
import sys
from shieldon.captcha.html import Html
from shieldon.captcha.proof_of_work_captcha import ProofOfWorkCaptcha
from shieldon.captcha.slider_captcha import SliderCaptcha
assert Html.__module__ in sys.modules and ".zip" in sys.modules[Html.__module__].__file__
print(len(Html.script(ProofOfWorkCaptcha.SCRIPT, None)) > 0)
print(len(Html.script(SliderCaptcha.SCRIPT, None)) > 0)
print(".shieldon-slider" in SliderCaptcha.STYLESHEET.read_text(encoding="utf-8"))
"""
    # -I -S: no site-packages, so the installed package cannot be found instead.
    result = subprocess.run(  # noqa: S603 -- our own interpreter and code
        [
            sys.executable,
            "-I",
            "-S",
            "-c",
            f"import sys; sys.path.insert(0, {str(archive)!r})\n{code}",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.split() == ["True", "True", "True"]
