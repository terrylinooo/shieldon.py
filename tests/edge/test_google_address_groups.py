"""GoogleAddressGroupsTest.php: Google Cloud Armor address groups and the service account."""

import base64
import json
import pickle
from collections.abc import Callable
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from tests.fakes import fake_google_cloud
from tests.fakes.fake_google_cloud import EMAIL, PROJECT, TOKEN, FakeGoogleCloud
from tests.fakes.scripted_edge_http import ScriptedEdgeHttp

from shieldon.clock.frozen_clock import FrozenClock
from shieldon.clock.timestamp import Timestamp
from shieldon.contracts.edge_http import EdgeHttp
from shieldon.edge._rsa import load_private_key
from shieldon.edge.access_token import AccessToken
from shieldon.edge.desired_blocklist import DesiredBlocklist
from shieldon.edge.edge_entry import EdgeEntry
from shieldon.edge.edge_response import EdgeResponse
from shieldon.edge.edge_set import EdgeSet
from shieldon.edge.edge_sync import EdgeSync
from shieldon.edge.edge_sync_failed import EdgeSyncFailed
from shieldon.edge.google_address_groups import GoogleAddressGroups
from shieldon.edge.google_service_account import GoogleServiceAccount
from shieldon.edge.invalid_edge_setting import InvalidEdgeSetting
from shieldon.enums.reason import Reason
from shieldon.rules.rule import Rule
from shieldon.storage.in_memory_rule_repository import InMemoryRuleRepository

SIGNED_IN = EdgeResponse(200, '{"access_token": "t", "expires_in": 3600}')


def cloud_armor(
    http: EdgeHttp,
    pauses: list[int] | None = None,
    clock: FrozenClock | None = None,
    ipv6: bool = True,
    max_polls: int = 120,
) -> GoogleAddressGroups:
    kept = [] if pauses is None else pauses

    return GoogleAddressGroups(
        http,
        GoogleServiceAccount(fake_google_cloud.service_account_key()),
        "shieldon-v4",
        "shieldon-v6" if ipv6 else None,
        clock=FrozenClock(1_765_000_000) if clock is None else clock,
        max_polls=max_polls,
        pause=kept.append,
    )


def signed_in_then(answer: EdgeResponse) -> ScriptedEdgeHttp:
    """Signs in, then answers every other request with ``answer``."""
    return ScriptedEdgeHttp(lambda method, url: SIGNED_IN if "oauth2" in url else answer)


def expect_google_failure(run: Callable[[], object], message: str) -> None:
    with pytest.raises(EdgeSyncFailed) as raised:
        run()

    assert str(raised.value) == message
    assert TOKEN not in str(raised.value)
    assert raised.value.provider == "Google Cloud Armor"


def cidrs(edge_set: EdgeSet) -> list[str]:
    return [e.cidr for e in edge_set.entries()]


def test_signs_in_with_a_jwt_the_accounts_key_signs_and_keeps_the_token_until_it_expires() -> None:
    api = FakeGoogleCloud()
    clock = FrozenClock(1_765_000_000)
    groups = cloud_armor(api, clock=clock)

    groups.read()
    groups.read()

    assert api.sign_ins() == 1
    assert api.assertions[0] == {
        "iss": EMAIL,
        "scope": "https://www.googleapis.com/auth/cloud-platform",
        "aud": "https://oauth2.googleapis.com/token",
        "iat": 1_765_000_000,
        "exp": 1_765_003_600,
    }
    assert api.requests[0].url == "https://oauth2.googleapis.com/token"
    assert api.requests[0].headers["Content-Type"] == "application/x-www-form-urlencoded"
    assert api.requests[1].headers["Authorization"] == "Bearer " + TOKEN

    clock.advance(3599 - 61)
    groups.read()

    assert api.sign_ins() == 1

    clock.advance(1)
    groups.read()

    assert api.sign_ins() == 2
    assert api.assertions[1]["iat"] == 1_765_003_539


def test_reads_both_address_groups() -> None:
    api = FakeGoogleCloud()
    api.groups["shieldon-v4"]["items"] = ["192.0.2.44", "198.51.100.0/24", "192.0.2.44/32"]
    api.groups["shieldon-v6"]["items"] = ["2001:db8::/48"]

    edge_set = cloud_armor(api).read()

    assert cidrs(edge_set) == ["192.0.2.44/32", "198.51.100.0/24", "2001:db8::/48"]
    assert edge_set.ref(EdgeEntry("192.0.2.44")) == "192.0.2.44"
    assert edge_set.duplicates() == ["ipv4 192.0.2.44/32"]
    assert api.calls() == [
        "GET projects/acme-prod/locations/global/addressGroups/shieldon-v4",
        "GET projects/acme-prod/locations/global/addressGroups/shieldon-v6",
    ]


def test_removes_items_as_google_holds_them_and_adds_the_new_ones_waiting_for_each_operation() -> (
    None
):
    api = FakeGoogleCloud()
    api.groups["shieldon-v4"]["items"] = ["192.0.2.44/32", "198.51.100.0/24", "192.0.2.44"]
    pauses: list[int] = []
    groups = cloud_armor(api, pauses)
    current = groups.read()

    after = groups.apply(
        current,
        [EdgeEntry("203.0.113.9", Reason.MANUAL_BAN), EdgeEntry("2001:db8::/48")],
        [EdgeEntry("198.51.100.0/24"), EdgeEntry("203.0.113.200")],
    )
    group = "projects/acme-prod/locations/global/addressGroups/"
    operation = "projects/acme-prod/locations/global/operations/operation-"

    assert api.items("shieldon-v4") == ["192.0.2.44/32", "203.0.113.9"]
    assert api.items("shieldon-v6") == ["2001:db8::/48"]
    assert api.calls()[2:] == [
        f"POST {group}shieldon-v4:removeItems",
        f"GET {operation}1",
        f"POST {group}shieldon-v4:addItems",
        f"GET {operation}2",
        f"POST {group}shieldon-v6:addItems",
        f"GET {operation}3",
    ]
    assert json.loads(api.requests[3].body) == {
        "items": ["192.0.2.44", "198.51.100.0/24", "203.0.113.200"]
    }
    assert api.requests[3].headers["Content-Type"] == "application/json"
    assert pauses == [1000, 1000, 1000]
    assert cidrs(after) == ["192.0.2.44/32", "203.0.113.9/32", "2001:db8::/48"]
    assert after.duplicates() == []


def test_does_not_poll_an_operation_that_is_done_at_once_nor_call_for_an_empty_batch() -> None:
    api = FakeGoogleCloud()
    api.pending_polls = 0
    pauses: list[int] = []
    groups = cloud_armor(api, pauses)

    groups.apply(EdgeSet(), [EdgeEntry("203.0.113.9")], [])
    groups.apply(EdgeSet(), [], [])

    assert api.calls() == [
        "POST projects/acme-prod/locations/global/addressGroups/shieldon-v4:addItems"
    ]
    assert pauses == []


def test_reports_an_operation_that_failed_or_is_still_running() -> None:
    api = FakeGoogleCloud()
    api.fail_with = "Address group capacity exceeded."

    expect_google_failure(
        lambda: cloud_armor(api).apply(EdgeSet(), [EdgeEntry("203.0.113.9")], []),
        "Google Cloud Armor could not apply the change: Address group capacity exceeded.",
    )

    api.fail_with = None
    api.pending_polls = 10

    expect_google_failure(
        lambda: cloud_armor(api, max_polls=3).apply(EdgeSet(), [EdgeEntry("203.0.113.9")], []),
        "Google Cloud Armor was still applying the change after about 3 seconds; the next run"
        " picks up where it stands.",
    )


def test_reports_an_operation_error_without_a_message() -> None:
    http = signed_in_then(
        EdgeResponse(
            200,
            '{"name": "projects/p1234/locations/global/operations/op-1", "done": true,'
            ' "error": {"code": 13}}',
        )
    )

    expect_google_failure(
        lambda: cloud_armor(http).apply(EdgeSet(), [EdgeEntry("203.0.113.9")], []),
        "Google Cloud Armor could not apply the change.",
    )


def test_syncs_the_address_groups_with_the_sites_permanent_bans_end_to_end() -> None:
    clock = FrozenClock(1_765_000_000)
    rules = InMemoryRuleRepository(clock)
    rules.save(Rule.deny("1.1.1.1", Reason.MANUAL_BAN, clock.now()))
    rules.save(Rule.deny("2606:4700::1", Reason.MANUAL_BAN, clock.now()))
    api = FakeGoogleCloud()
    api.pending_polls = 0
    api.groups["shieldon-v4"]["items"] = ["3.3.3.3"]
    sync = EdgeSync(DesiredBlocklist(rules), {"google": cloud_armor(api)})

    assert sync.run(dry_run=True)["google"].summary() == (
        "google (Google Cloud Armor): dry run, would add 2 and remove 1, 0 unchanged"
    )
    assert sync.run()["google"].summary() == (
        "google (Google Cloud Armor): 2 added, 1 removed, 0 unchanged"
    )
    assert api.items("shieldon-v4") == ["1.1.1.1"]
    assert api.items("shieldon-v6") == ["2606:4700::1"]
    assert sync.run()["google"].summary() == (
        "google (Google Cloud Armor): 0 added, 0 removed, 2 unchanged"
    )


def test_removes_a_hand_made_ipv4_mapped_item_from_the_ipv6_group_and_adds_the_ipv4_ban() -> None:
    clock = FrozenClock(1_765_000_000)
    rules = InMemoryRuleRepository(clock)
    rules.save(Rule.deny("1.1.1.1", Reason.MANUAL_BAN, clock.now()))
    api = FakeGoogleCloud()
    api.pending_polls = 0
    api.groups["shieldon-v6"]["items"] = ["::ffff:1.1.1.1"]
    groups = cloud_armor(api)

    assert groups.read().entries() == []
    assert groups.read().duplicates() == ["ipv6 ::ffff:1.1.1.1"]

    sync = EdgeSync(DesiredBlocklist(rules), {"google": groups})

    assert sync.run()["google"].summary() == (
        "google (Google Cloud Armor): 1 added, 1 removed, 0 unchanged; 1 duplicate items"
    )
    assert api.items("shieldon-v4") == ["1.1.1.1"]
    assert api.items("shieldon-v6") == []
    assert groups.read().duplicates() == []


def test_holds_the_versions_it_has_a_group_for() -> None:
    groups = cloud_armor(FakeGoogleCloud(), ipv6=False)

    assert groups.normalize(EdgeEntry("2001:db8::1")) is None
    assert groups.normalize(EdgeEntry("1.1.1.1")) is not None
    assert groups.provider() == "Google Cloud Armor"
    assert groups.batch_size() == 1000
    assert groups.project_id == "acme-prod"


def test_reports_googles_errors_with_the_token_redacted() -> None:
    http = ScriptedEdgeHttp(
        lambda method, url: (
            EdgeResponse(200, f'{{"access_token": "{TOKEN}", "expires_in": 3600}}')
            if "oauth2" in url
            else fake_google_cloud.error(
                403,
                "PERMISSION_DENIED",
                f"Permission 'networksecurity.addressGroups.get' denied for {TOKEN}",
            )
        )
    )

    expect_google_failure(
        lambda: cloud_armor(http).read(),
        "Google Cloud Armor answered with HTTP 403: PERMISSION_DENIED: Permission"
        " 'networksecurity.addressGroups.get' denied for [redacted]",
    )


_NO_SIGN_IN = "Google Cloud Armor gave an unexpected answer: no access token from the sign-in."


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        pytest.param(
            EdgeResponse(
                400, '{"error": "invalid_grant", "error_description": "Invalid JWT Signature."}'
            ),
            "Google Cloud Armor could not sign in (HTTP 400): invalid_grant: Invalid JWT"
            " Signature.",
            id="invalid grant",
        ),
        pytest.param(
            EdgeResponse(401, '{"error": "invalid_client"}'),
            "Google Cloud Armor could not sign in (HTTP 401): invalid_client",
            id="error only",
        ),
        pytest.param(
            EdgeResponse(502, "<html>"),
            "Google Cloud Armor could not sign in (HTTP 502).",
            id="HTML",
        ),
        pytest.param(EdgeResponse(200, '{"token_type": "Bearer"}'), _NO_SIGN_IN, id="no token"),
        pytest.param(EdgeResponse(200, '{"access_token": "t"}'), _NO_SIGN_IN, id="no expiry"),
        pytest.param(
            EdgeResponse(200, '{"access_token": "a b", "expires_in": 60}'),
            _NO_SIGN_IN,
            id="token with a space",
        ),
        pytest.param(
            EdgeResponse(200, '{"access_token": "t", "expires_in": true}'),
            _NO_SIGN_IN,
            id="expiry a boolean",
        ),
        pytest.param(
            EdgeResponse(200, '{"access_token": "t", "expires_in": 0}'),
            _NO_SIGN_IN,
            id="expiry of zero",
        ),
    ],
)
def test_reports_a_sign_in_google_refuses(answer: EdgeResponse, message: str) -> None:
    http = ScriptedEdgeHttp(lambda method, url: answer)

    expect_google_failure(lambda: cloud_armor(http).read(), message)


def test_takes_an_expiry_sent_as_a_numeric_string() -> None:
    http = ScriptedEdgeHttp(
        lambda method, url: (
            EdgeResponse(200, '{"access_token": "t", "expires_in": "3600"}')
            if "oauth2" in url
            else EdgeResponse(200, '{"type": "IPV4"}')
        )
    )

    assert cloud_armor(http, ipv6=False).read().count() == 0


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        pytest.param(
            EdgeResponse(200, "oops"), "Google Cloud Armor answered with HTTP 200.", id="not JSON"
        ),
        pytest.param(
            EdgeResponse(200, '{"type": "IPV6"}'),
            'Google Cloud Armor gave an unexpected answer: the ipv4 address group "shieldon-v4"'
            " is not of type IPV4; give each address version its own group.",
            id="wrong type",
        ),
        pytest.param(
            EdgeResponse(200, '{"type": "IPV4", "items": "1.1.1.1"}'),
            "Google Cloud Armor gave an unexpected answer: the address group items are not a list.",
            id="items not a list",
        ),
        pytest.param(
            EdgeResponse(200, '{"type": "IPV4", "items": ["nope"]}'),
            "Google Cloud Armor gave an unexpected answer: an item that cannot be read.",
            id="unreadable item",
        ),
    ],
)
def test_refuses_answers_it_does_not_understand(answer: EdgeResponse, message: str) -> None:
    expect_google_failure(lambda: cloud_armor(signed_in_then(answer)).read(), message)


@pytest.mark.parametrize(
    "answer",
    [
        pytest.param("{}", id="none"),
        pytest.param('{"name": "https://evil.example/x"}', id="another host"),
        pytest.param(
            '{"name": "projects/p/locations/global/operations/../../addressGroups/x"}',
            id="a path",
        ),
    ],
)
def test_refuses_a_change_without_a_usable_operation_name(answer: str) -> None:
    http = signed_in_then(EdgeResponse(200, answer))

    expect_google_failure(
        lambda: cloud_armor(http).apply(EdgeSet(), [EdgeEntry("203.0.113.9")], []),
        "Google Cloud Armor gave an unexpected answer: no operation name for the change.",
    )


def test_waits_with_usleep_by_default_and_takes_the_project_from_the_settings() -> None:
    api = FakeGoogleCloud()
    groups = GoogleAddressGroups(
        api,
        GoogleServiceAccount(fake_google_cloud.service_account_key(None)),
        "shieldon-v4",
        project_id="acme-prod",
        poll_millis=1,
    )

    groups.apply(EdgeSet(), [EdgeEntry("203.0.113.9")], [])

    assert api.items("shieldon-v4") == ["203.0.113.9"]


_KEEP = object()


@pytest.mark.parametrize(
    ("key", "kwargs", "setting"),
    [
        pytest.param(None, {"ipv4_group": "a"}, "google_project_id", id="no project"),
        pytest.param(
            _KEEP,
            {"ipv4_group": "a", "project_id": "Acme Prod"},
            "google_project_id",
            id="bad project",
        ),
        pytest.param(
            _KEEP, {"ipv4_group": "a", "location": "Global/x"}, "google_location", id="location"
        ),
        pytest.param(_KEEP, {}, "google_ipv4_group", id="no group"),
        pytest.param(_KEEP, {"ipv6_group": "a/b"}, "google_ipv6_group", id="bad group"),
        pytest.param(
            _KEEP,
            {"ipv4_group": "a", "batch_size": 20_001},
            "google_batch_size",
            id="batch too large",
        ),
        pytest.param(
            _KEEP, {"ipv4_group": "a", "max_polls": 0}, "google_batch_size", id="no polls"
        ),
    ],
)
def test_refuses_malformed_settings(key: object, kwargs: dict[str, Any], setting: str) -> None:
    project = PROJECT if key is _KEEP else None
    account = GoogleServiceAccount(fake_google_cloud.service_account_key(project))

    with pytest.raises(InvalidEdgeSetting) as raised:
        GoogleAddressGroups(FakeGoogleCloud(), account, **kwargs)

    assert raised.value.key == setting


@pytest.mark.parametrize(
    "key",
    [
        pytest.param("-----BEGIN PRIVATE KEY-----", id="not JSON"),
        pytest.param(
            '{"type": "authorized_user", "client_email": "a@b", "private_key": "x"}',
            id="a user key",
        ),
        pytest.param('{"type": "service_account", "private_key": "x"}', id="no email"),
        pytest.param(
            '{"type": "service_account", "client_email": "a@b.c", "private_key":'
            ' "-----BEGIN PRIVATE KEY-----\\nnope\\n-----END PRIVATE KEY-----"}',
            id="unreadable key",
        ),
    ],
)
def test_refuses_a_key_that_is_not_a_service_accounts_without_quoting_it(key: str) -> None:
    with pytest.raises(InvalidEdgeSetting) as raised:
        GoogleServiceAccount(key)

    assert raised.value.key == "google_credentials"
    assert "PRIVATE" not in str(raised.value)


def test_keeps_the_private_key_and_the_token_out_of_var_dump_and_serialize() -> None:
    api = FakeGoogleCloud()
    account = GoogleServiceAccount(fake_google_cloud.service_account_key())
    account.access_token(api, FrozenClock(1_765_000_000))
    shown = repr(account) + repr(
        [getattr(account, name) for name in GoogleServiceAccount.__slots__]
    )
    token = account._token
    assert token is not None
    shown += repr(token.value)

    assert "PRIVATE KEY" not in shown
    assert TOKEN not in shown
    assert "[redacted]" in shown

    with pytest.raises(TypeError):
        pickle.dumps(account)


# -- Python-only cases ---------------------------------------------------------


def test_signs_the_jwt_as_openssl_does() -> None:
    account = GoogleServiceAccount(fake_google_cloud.service_account_key())
    jwt = account.assertion(1_765_000_000).split(".")

    assert len(jwt) == 3
    assert fake_google_cloud.verifies(
        f"{jwt[0]}.{jwt[1]}".encode(),
        base64.urlsafe_b64decode(jwt[2] + "=" * (-len(jwt[2]) % 4)),
    )


def test_keeps_a_token_no_longer_than_a_century() -> None:
    clock = FrozenClock(1_765_000_000)
    token = AccessToken.from_response(
        "Google Cloud Armor",
        EdgeResponse(200, '{"access_token": "t", "expires_in": 99999999999999999999}'),
        clock.now(),
    )

    assert token.is_fresh_at(clock.now())
    assert token.expires_at.year == 2125


def test_keeps_a_token_for_elapsed_seconds_across_a_daylight_saving_change() -> None:
    # 01:30 EDT, half an hour before New York falls back to EST.
    now = datetime(2026, 11, 1, 1, 30, tzinfo=ZoneInfo("America/New_York"))
    token = AccessToken.from_response(
        "Google Cloud Armor", EdgeResponse(200, '{"access_token": "t", "expires_in": 3600}'), now
    )

    assert Timestamp.of(token.expires_at) - Timestamp.of(now) == 3600


def test_signs_with_the_signer_it_is_given_and_reads_no_private_key() -> None:
    key = load_private_key(json.loads(fake_google_cloud.service_account_key())["private_key"])
    assert key is not None
    signed: list[bytes] = []

    def signer(data: bytes) -> bytes:
        signed.append(data)
        return key.sign_sha256(data)

    for private_key in [None, "-----BEGIN PRIVATE KEY-----\nnope\n-----END PRIVATE KEY-----"]:
        signed.clear()
        settings: dict[str, str] = {
            "type": "service_account",
            "client_email": EMAIL,
            "project_id": PROJECT,
        }
        if private_key is not None:
            settings["private_key"] = private_key
        account = GoogleServiceAccount(json.dumps(settings), signer=signer)
        jwt = account.assertion(1_765_000_000).split(".")

        assert signed == [f"{jwt[0]}.{jwt[1]}".encode()]
        assert fake_google_cloud.verifies(
            signed[0], base64.urlsafe_b64decode(jwt[2] + "=" * (-len(jwt[2]) % 4))
        )
        assert account._private_key is None

    # Google takes the JWT the signer signed.
    assert account.access_token(FakeGoogleCloud(), FrozenClock(1_765_000_000)) == TOKEN


def test_refuses_a_key_without_a_private_key_when_no_signer_is_given() -> None:
    with pytest.raises(InvalidEdgeSetting) as raised:
        GoogleServiceAccount('{"type": "service_account", "client_email": "a@b.c"}')

    assert raised.value.key == "google_credentials"
