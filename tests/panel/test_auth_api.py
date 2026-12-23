"""Signing in and out, sudo mode and the account, beyond the contract's cases."""

import json
import logging
from dataclasses import replace
from typing import Any

import pytest
from tests.fakes.databases import connect, random_prefix
from tests.fakes.panel_cases import Client, start
from tests.fakes.panels import NOW, SEED, make_panel, password_of
from tests.fakes.recording_audit import RecordingAudit

from shieldon.auth.totp import Totp
from shieldon.enums.audit_actor_type import AuditActorType
from shieldon.enums.role import Role
from shieldon.panel.accounts.in_memory_account_store import InMemoryAccountStore
from shieldon.panel.audit.sql_audit_log import SqlAuditLog
from shieldon.panel.auth.in_memory_two_factor_policy_store import InMemoryTwoFactorPolicyStore
from shieldon.panel.call import PanelCall
from shieldon.panel.panel import Panel, _issuer
from shieldon.panel.request import PanelRequest
from shieldon.panel.routes import ROUTES, PanelRoute
from shieldon.storage.sql.database import Database

ADA_SECRET = str(next(u for u in SEED["users"] if u["username"] == "ada")["two_factor"]["secret"])


def client(user: str | None = None, **options: Any) -> Client:
    """A fresh panel on the seed, ``user`` signed in through the API."""
    panel, clock = make_panel(**options)
    signed = Client(panel, clock)

    if user is None:
        signed.send({"method": "GET", "path": "/api/auth/session"})
    else:
        signed.sign_in(user)

    return signed


def post(signed: Client, path: str, data: dict[str, Any] | None = None) -> tuple[int, Any]:
    spec: dict[str, Any] = {"method": "POST", "path": path}

    if data is not None:
        spec["body"] = data

    answer = signed.send(spec)

    return answer.status, json.loads(answer.body) if answer.body else None


def get(signed: Client, path: str) -> tuple[int, Any]:
    answer = signed.send({"method": "GET", "path": path})

    return answer.status, json.loads(answer.body)


def test_records_every_sign_in_failure_and_sign_out_in_the_audit() -> None:
    audit = RecordingAudit()
    guest = client(audit=audit)

    post(guest, "/api/auth/login", {"username": "nobody", "password": "not the password"})
    post(guest, "/api/auth/login", {"username": "ada", "password": password_of("ada")})
    post(guest, "/api/auth/two-factor", {"code": "000000"})
    post(guest, "/api/auth/two-factor", {"code": Totp.code(ADA_SECRET, NOW)})
    post(guest, "/api/auth/confirm", {"password": "not the password"})
    post(guest, "/api/auth/confirm", {"password": password_of("ada")})
    post(guest, "/api/auth/logout")

    assert audit.events() == [
        "session.login_failed",
        "session.two_factor_failed",
        "session.login",
        "session.confirm_failed",
        "session.confirm",
        "session.logout",
    ]
    failed, _, login, confirm_failed, confirmed, logout = audit.records
    assert (failed.actor.type, failed.actor.id, failed.target) == (
        AuditActorType.GUEST,
        None,
        "nobody",
    )
    assert (login.actor.type, login.actor.id, login.actor.name) == (
        AuditActorType.ACCOUNT,
        "1",
        "ada",
    )
    assert login.after == {"two_factor": True, "with": "totp"}
    assert (login.ip, login.user_agent, login.at) == ("127.0.0.1", "ShieldonContract/1.0", NOW)
    assert confirm_failed.after == {"with": "password"}
    assert confirmed.after == {"with": "password"}
    assert logout.target is None
    assert "not the password" not in repr(audit.records)


def test_a_recovery_code_signs_in_and_confirms_and_says_how_many_are_left() -> None:
    audit = RecordingAudit()
    guest = client(audit=audit)
    codes = next(u for u in SEED["users"] if u["username"] == "ada")["two_factor"]["recovery_codes"]

    post(guest, "/api/auth/login", {"username": "ada", "password": password_of("ada")})
    status, session = post(guest, "/api/auth/two-factor", {"code": codes[0]})

    assert (status, session["state"]) == (200, "signed_in")

    status, confirmed = post(guest, "/api/auth/confirm", {"code": codes[1]})

    assert (status, confirmed) == (200, {"confirmed": True})
    assert [record.after for record in audit.records] == [
        {"two_factor": True, "with": "recovery_code", "codes_left": 9},
        {"with": "recovery_code", "codes_left": 8},
    ]
    assert get(guest, "/api/account")[1]["two_factor"]["recovery_left"] == 8


def test_signs_in_and_out_when_the_audit_log_cannot_be_written(
    caplog: pytest.LogCaptureFixture,
) -> None:
    # A site that upgraded without running "shieldon migrate": no panel_audit.
    connection = connect()
    audit = SqlAuditLog(Database(connection, random_prefix()))
    guest = client(audit=audit)
    password = password_of("vera")

    with caplog.at_level(logging.ERROR, logger="shieldon.panel"):
        failed, _ = post(guest, "/api/auth/login", {"username": "vera", "password": "wrong"})
        status, session = post(guest, "/api/auth/login", {"username": "vera", "password": password})
        signed_out, _ = post(guest, "/api/auth/logout")

    assert (failed, status, session["state"], signed_out) == (422, 200, "signed_in", 200)
    assert [record.getMessage() for record in caplog.records] == [
        f"Shieldon's panel could not write {event} to its audit log: OperationalError"
        for event in ("session.login_failed", "session.login", "session.logout")
    ]
    # Neither the record nor the driver's message is logged.
    assert password not in caplog.text
    assert "vera" not in caplog.text
    assert "127.0.0.1" not in caplog.text
    connection.close()


def test_records_the_account_s_changes_in_the_audit() -> None:
    audit = RecordingAudit()
    vera = client("vera", audit=audit)
    _, begun = post(vera, "/api/account/two-factor")
    post(vera, "/api/account/two-factor/confirm", {"code": "000000"})
    post(vera, "/api/account/two-factor/confirm", {"code": Totp.code(begun["secret"], NOW)})
    post(vera, "/api/account/two-factor/recovery-codes")
    vera.send({"method": "DELETE", "path": "/api/account/two-factor"})
    new = "another long passphrase"
    change = {"method": "PUT", "path": "/api/account/password"}
    vera.send({**change, "body": {"current_password": "wrong", "password": new,
                                  "password_confirmation": new}})  # fmt: skip
    vera.send({**change, "body": {"current_password": password_of("vera"), "password": new,
                                  "password_confirmation": new}})  # fmt: skip

    assert audit.events() == [
        "session.login",
        "account.two_factor_setup_failed",
        "account.two_factor_enabled",
        "account.recovery_codes",
        "account.two_factor_disabled",
        "session.confirm_failed",
        "account.password",
    ]
    assert audit.records[5].after == {"with": "current_password"}
    assert {record.target for record in audit.records} == {"vera"}


def test_signing_in_renews_the_session_id_and_confirming_too() -> None:
    guest = client()
    first = guest.cookie

    post(guest, "/api/auth/login", {"username": "vera", "password": password_of("vera")})
    signed = guest.cookie
    post(guest, "/api/auth/confirm", {"password": password_of("vera")})

    assert len({first, signed, guest.cookie}) == 3
    # The old ids let no one in.
    guest.cookie = signed
    assert get(guest, "/api/account")[0] == 401


def test_changing_the_password_ends_the_account_s_other_sessions() -> None:
    panel, clock = make_panel()
    here, there = Client(panel, clock), Client(panel, clock)
    here.sign_in("vera")
    there.sign_in("vera")
    new = "another long passphrase"

    answer = here.send(
        {
            "method": "PUT",
            "path": "/api/account/password",
            "body": {
                "current_password": password_of("vera"),
                "password": new,
                "password_confirmation": new,
            },
        }
    )

    assert answer.status == 200
    assert answer.header("x-ratelimit-remaining") == "9"
    assert get(here, "/api/auth/session")[1]["state"] == "signed_in"
    assert get(there, "/api/auth/session")[1]["state"] == "guest"


def test_refuses_a_new_password_the_rules_refuse() -> None:
    vera = client("vera")

    answer = vera.send(
        {
            "method": "PUT",
            "path": "/api/account/password",
            "body": {
                "current_password": password_of("vera"),
                "password": "too short",
                "password_confirmation": "too short",
            },
        }
    )

    assert answer.status == 422
    assert list(json.loads(answer.body)["errors"]) == ["password"]


def test_a_challenge_ends_when_the_password_changes_or_the_account_is_gone() -> None:
    guest = client()
    post(guest, "/api/auth/login", {"username": "ada", "password": password_of("ada")})
    ada = guest.panel.accounts.find_by_username("ada")
    assert ada is not None
    guest.panel.accounts.set_password(ada, "a brand new passphrase")

    assert get(guest, "/api/auth/session")[1]["state"] == "guest"

    status, answer = post(guest, "/api/auth/two-factor", {"code": Totp.code(ADA_SECRET, NOW)})

    assert (status, answer["reason"]) == (401, "expired")


def test_a_password_for_an_account_with_a_second_factor_signs_out_whoever_was_in() -> None:
    vera = client("vera")

    _, session = post(vera, "/api/auth/login", {"username": "ada", "password": password_of("ada")})

    assert (session["state"], session["user"]) == ("two_factor", None)
    assert get(vera, "/api/account")[0] == 401


def test_says_when_no_owner_exists_yet() -> None:
    _, session = get(client(accounts=InMemoryAccountStore()), "/api/auth/session")

    assert session["setup_required"] is True
    assert get(client("vera"), "/api/auth/session")[1]["setup_required"] is False


def test_the_policy_keeps_two_factor_on_for_a_role_that_requires_it() -> None:
    ada = client("ada", two_factor_policy=InMemoryTwoFactorPolicyStore([Role.OWNER]))

    answer = ada.send({"method": "DELETE", "path": "/api/account/two-factor"})

    assert answer.status == 422
    assert list(json.loads(answer.body)["errors"]) == ["two_factor"]


def test_the_route_limit_refuses_past_its_count_with_its_headers() -> None:
    vera = client("vera")

    for remaining in range(19, -1, -1):
        answer = vera.send(
            {
                "method": "POST",
                "path": "/api/auth/confirm",
                "body": {"password": password_of("vera")},
            }
        )
        assert (answer.status, answer.header("x-ratelimit-remaining")) == (200, str(remaining))

    answer = vera.send(
        {"method": "POST", "path": "/api/auth/confirm", "body": {"password": password_of("vera")}}
    )

    assert answer.status == 429
    assert json.loads(answer.body) == {"message": "Too Many Attempts."}
    assert answer.header("retry-after") == "60"
    assert answer.header("x-ratelimit-limit") == "20"
    assert answer.header("x-ratelimit-remaining") == "0"


def test_a_form_without_the_csrf_token_gets_the_expired_page() -> None:
    panel, _ = make_panel()

    answer = panel.handle(PanelRequest("POST", "/shieldon/api/auth/logout"))

    assert answer.status == 419
    assert answer.header("content-type") == "text/html; charset=utf-8"
    assert b"419 Page Expired" in answer.body


def test_refuses_an_operation_without_its_permission(monkeypatch: pytest.MonkeyPatch) -> None:
    guarded = PanelRoute(
        method="GET",
        path="/api/x",
        operation_id="x",
        handler="session",
        auth="signed_in",
        permission=("dashboard:view", "users:view"),
    )
    monkeypatch.setattr("shieldon.panel.panel.ROUTES", (guarded, *ROUTES))
    nora, vera, ada = client("nora"), client("vera"), client("ada")

    assert get(nora, "/api/x") == (
        403,
        {
            "message": "You do not have permission to do this.",
            "reason": "forbidden",
            "permission": "dashboard:view",
        },
    )
    assert get(vera, "/api/x")[1]["permission"] == "users:view"
    assert get(ada, "/api/x")[0] == 200


def test_a_handler_never_takes_a_guest_for_someone_signed_in() -> None:
    panel, _ = make_panel()
    _, session = panel.sessions.start()
    call = PanelCall(PanelRequest("GET", "/shieldon/api/account"), session, None)

    with pytest.raises(RuntimeError, match="A guest reached"):
        call.account()

    assert isinstance(panel.two_factor.recovery_left, object)


def test_names_the_issuer_after_the_site() -> None:
    assert _issuer("") == "Shieldon"
    assert _issuer(" Shieldon ") == "Shieldon"
    assert _issuer(" My Shop ") == "Shieldon (My Shop)"

    vera = client("vera", app_name="My Shop")
    _, begun = post(vera, "/api/account/two-factor")

    assert begun["uri"].startswith("otpauth://totp/Shieldon%20%28My%20Shop%29:vera?")


def test_confirming_outside_a_sign_in_changes_nothing() -> None:
    panel: Panel = start({"actor": {"user": None}}).panel
    _, session = panel.sessions.start()

    assert panel.auth.confirm(session) is session


@pytest.mark.parametrize(
    "raw",
    [
        # A lone surrogate: Python parses it into a str that cannot be encoded.
        b'{"username":"ada","password":"\\ud800abcdefghijkl"}',
        b'{"username":"\\ud800","password":"x"}',
        b'{"\\udc00":"x","username":"ada"}',
        # Nested past the parser's recursion, and past PHP's depth of 512.
        b"[" * 200_000,
        b'{"username":"ada","password":"x","a":' + b"[" * 512 + b"]" * 512 + b"}",
    ],
)
def test_a_body_php_cannot_decode_is_empty_input(raw: bytes) -> None:
    guest = client()
    signed = client("vera")

    for who, method, path, field in (
        (guest, "POST", "/api/auth/login", "username"),
        (signed, "PUT", "/api/account/password", "current_password"),
    ):
        request = replace(who.request({"method": method, "path": path, "body": {}}), body=raw)
        answer = who.panel.handle(request)

        assert answer.status == 422
        assert field in json.loads(answer.body)["errors"]


def test_the_api_s_answers_are_never_cached() -> None:
    vera = client("vera")
    # Just signed in, so in sudo mode: the answer holds the new TOTP secret.
    answer = vera.send({"method": "POST", "path": "/api/account/two-factor"})

    assert answer.status == 200
    assert "secret" in json.loads(answer.body)
    assert answer.header("cache-control") == "no-store, private"
    assert (
        vera.send({"method": "GET", "path": "/api/account"}).header("cache-control")
        == "no-store, private"
    )
    # The pages keep their own.
    assert vera.send({"method": "GET", "path": "/logo"}).header("cache-control") is None
