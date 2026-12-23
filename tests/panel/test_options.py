"""PanelOptions: what the panel refuses to start with."""

import pytest
from tests.fakes.panels import SECRET_KEY

from shieldon.enums.panel_locale import PanelLocale
from shieldon.panel import stores
from shieldon.panel.accounts.in_memory_account_store import InMemoryAccountStore
from shieldon.panel.limits.sql_limit_store import SqlLimitStore
from shieldon.panel.options import PanelOptions
from shieldon.panel.sessions.in_memory_session_store import InMemorySessionStore


def options(**changes: object) -> PanelOptions:
    return PanelOptions(secret_key=SECRET_KEY, accounts=InMemoryAccountStore(), **changes)  # type: ignore[arg-type]


def test_has_the_contract_s_defaults() -> None:
    made = options()

    assert made.path == "/shieldon"
    assert made.session_minutes == 30
    assert made.secure_cookie is True
    assert made.cookie_name == "shieldon_session"
    assert made.app_name == "Shieldon"
    assert made.locale is PanelLocale.ENGLISH
    assert made.hasher.iterations == 600_000
    assert isinstance(made.sessions, InMemorySessionStore)
    assert made.sessions is not options().sessions, "each panel has its own"
    assert SECRET_KEY not in repr(made)


def test_takes_a_locale_by_its_value() -> None:
    assert options(locale="ar").locale is PanelLocale.ARABIC

    with pytest.raises(ValueError, match=r"'xx' is not a valid PanelLocale"):
        options(locale="xx")


def test_refuses_a_short_secret_key() -> None:
    with pytest.raises(ValueError, match=r"^The panel's secret_key must have at least 32"):
        PanelOptions(secret_key="short", accounts=InMemoryAccountStore())  # noqa: S106


@pytest.mark.parametrize(
    "path", ["", "/", "shieldon", "/shieldon/", "//x", "/a b", "/a?b", "/a/../b/"]
)
def test_refuses_a_path_that_is_not_a_plain_path(path: str) -> None:
    with pytest.raises(ValueError, match=r"^The panel's path is"):
        options(path=path)


def test_refuses_a_bad_cookie_name_or_minutes() -> None:
    with pytest.raises(ValueError, match=r'^"a b" is not a cookie name'):
        options(cookie_name="a b")

    for minutes in [0, -5, True]:
        with pytest.raises(ValueError, match=r"^session_minutes must be 1 or more"):
            options(session_minutes=minutes)


def test_every_store_has_one_import_path() -> None:
    assert stores.SqlLimitStore is SqlLimitStore
    assert all(hasattr(stores, name) for name in stores.__all__)
