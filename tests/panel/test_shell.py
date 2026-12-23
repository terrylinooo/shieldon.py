"""The shell: the page every page of the panel is, with its bootstrap."""

import json
import re

import pytest

from shieldon.enums.panel_locale import PanelLocale
from shieldon.panel.shell import Shell, ShellBootstrap

BOOTSTRAP: ShellBootstrap = {
    "basePath": "/shieldon",
    "apiPath": "/shieldon/api",
    "csrfToken": "token",
    "locale": "en",
    "appName": "Shop </script><script>alert('x') & co",
    "logo": {"url": None, "custom": False, "max_bytes": 262144},
    "auth": "shieldon",
}


def bootstrap_of(page: str) -> object:
    match = re.search(
        r'<script type="application/json" id="shieldon-panel-config">(.*?)</script>', page, re.S
    )
    assert match is not None
    return json.loads(match[1])


def test_holds_what_the_contract_lists() -> None:
    page = Shell.render(
        PanelLocale.ENGLISH, "/shieldon/static", "assets/main.js", ["assets/main.css"], BOOTSTRAP
    )

    assert page.startswith('<!DOCTYPE html>\n<html lang="en" dir="ltr">')
    assert '<meta name="robots" content="noindex, nofollow">' in page
    assert '<meta name="color-scheme" content="light">' in page
    assert 'href="/shieldon/static/favicon.svg"' in page
    assert 'href="/shieldon/static/favicon-32.png"' in page
    assert 'href="/shieldon/static/apple-touch-icon.png"' in page
    assert '<link rel="stylesheet" href="/shieldon/static/assets/main.css">' in page
    assert '<script type="module" src="/shieldon/static/assets/main.js"></script>' in page
    assert (
        '<div id="shieldon-panel">\n        '
        '<p class="shieldon-shell-note">Loading the Shieldon panel…' in page
    )
    assert "<noscript>" in page
    assert 'role="alert"' not in page
    assert bootstrap_of(page) == BOOTSTRAP


def test_keeps_the_bootstrap_from_closing_its_script() -> None:
    page = Shell.render(PanelLocale.ENGLISH, "/s", "a.js", [], BOOTSTRAP)

    assert "</script><script>alert" not in page
    assert "\\u003C/script\\u003E" in page
    assert "\\u0027x\\u0027" in page
    assert "\\u0026 co" in page


@pytest.mark.parametrize("locale", list(PanelLocale))
def test_speaks_every_locale(locale: PanelLocale) -> None:
    page = Shell.render(locale, "/s", "a.js", [], BOOTSTRAP)
    direction = "rtl" if locale is PanelLocale.ARABIC else "ltr"

    assert f'<html lang="{locale.value.replace("_", "-")}" dir="{direction}">' in page


def test_says_when_the_build_is_missing() -> None:
    page = Shell.render(PanelLocale.ENGLISH, "/s", None, [], BOOTSTRAP)

    assert '<div role="alert" class="shieldon-shell-note shieldon-shell-alert">' in page
    assert "npm run build" in page
    assert 'type="module"' not in page
