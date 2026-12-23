"""PanelAuth: who a session is signed in as, and for how long."""

from dataclasses import replace

from tests.fakes.panels import NOW, make_panel

from shieldon.panel.sessions.panel_session import PanelSession


def test_a_guest_is_no_one() -> None:
    panel, _ = make_panel()
    session = PanelSession("t", NOW + 10)

    assert panel.auth.actor(session) == (None, session)
    assert not panel.auth.confirmed(session)


def test_a_sign_in_holds_and_is_seen_again() -> None:
    panel, clock = make_panel()
    ada = panel.accounts.find_by_username("ada")
    assert ada is not None
    session = panel.auth.sign_in(PanelSession("t", NOW + 10), ada)

    assert session.sign_in is not None
    assert (session.sign_in.seen, session.sign_in.confirmed) == (NOW, NOW)
    assert panel.auth.confirmed(session)

    clock.advance(30 * 60)
    actor, seen = panel.auth.actor(session)

    assert actor is not None
    assert actor.account.username == "ada"
    assert actor.permissions.equals(ada.permissions)
    assert seen.sign_in is not None
    assert seen.sign_in.seen == NOW + 30 * 60
    assert not panel.auth.confirmed(seen), "15 minutes for sudo mode"


def test_a_sign_in_ends_after_the_session_minutes_without_a_request() -> None:
    panel, clock = make_panel(session_minutes=5)
    ada = panel.accounts.find_by_username("ada")
    assert ada is not None
    session = panel.auth.sign_in(PanelSession("t", NOW + 10), ada)
    clock.advance(5 * 60 + 1)

    assert panel.auth.actor(session) == (None, replace(session, sign_in=None))


def test_a_sign_in_ends_with_a_new_password_or_without_the_account() -> None:
    panel, _ = make_panel()
    ada = panel.accounts.find_by_username("ada")
    assert ada is not None
    session = panel.auth.sign_in(PanelSession("t", NOW + 10), ada)
    gone = replace(session, sign_in=replace(session.sign_in, account_id=99))  # type: ignore[type-var]

    assert panel.auth.actor(gone)[0] is None

    panel.accounts.set_password(ada, "a brand new password")

    assert panel.auth.actor(session) == (None, replace(session, sign_in=None))
