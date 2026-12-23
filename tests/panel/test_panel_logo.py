"""PanelLogo: which logo the panel shows."""

import pytest
from tests.fakes.logo_files import LogoFiles

from shieldon.branding.logo import Logo
from shieldon.panel.logo.no_logo_store import NoLogoStore
from shieldon.panel.logo.panel_logo import PanelLogo


class Stored:
    def get(self) -> Logo | None:
        return Logo(LogoFiles.SVG)


@pytest.mark.parametrize(
    ("configured", "url"),
    [
        (None, None),
        ("", None),
        ("  https://cdn.example.com/a.png ", "https://cdn.example.com/a.png"),
        ("HTTP://cdn.example.com/a.png", "HTTP://cdn.example.com/a.png"),
        ("/static/logo.svg", "/static/logo.svg"),
        ("//evil.example/logo.svg", None),
        ("javascript:alert(1)", None),
        ("data:image/svg+xml,<svg/>", None),
        ("logo.svg", None),
    ],
)
def test_shows_a_configured_logo_only_when_it_is_a_url_or_a_path(
    configured: str | None, url: str | None
) -> None:
    assert PanelLogo(NoLogoStore(), "/shieldon", configured).state() == {
        "url": url,
        "custom": False,
        "max_bytes": Logo.MAX_BYTES,
    }


def test_the_uploaded_logo_comes_first() -> None:
    state = PanelLogo(Stored(), "/admin", "https://cdn.example.com/a.png").state()

    assert state["custom"] is True
    assert state["url"] == f"/admin/logo?v={Logo(LogoFiles.SVG).version()}"
    assert PanelLogo.default_state() == {"url": None, "custom": False, "max_bytes": 262144}
