"""EdgeProvidersTest.php: the built-in edge drivers, from settings."""

import logging
from pathlib import Path

import pytest
from tests.fakes import fake_aws_waf, fake_azure, fake_cloudflare, fake_google_cloud
from tests.fakes.fake_aws_waf import FakeAwsWaf
from tests.fakes.fake_azure import FakeAzure
from tests.fakes.fake_cloudflare import FakeCloudflare
from tests.fakes.fake_google_cloud import FakeGoogleCloud

from shieldon.edge.aws_waf_ip_sets import AwsWafIpSets
from shieldon.edge.azure_waf_policy import AzureWafPolicy
from shieldon.edge.cloudflare_ip_list import CloudflareIpList
from shieldon.edge.edge_entry import EdgeEntry
from shieldon.edge.edge_log import LOGGER, Report
from shieldon.edge.edge_providers import EdgeProviders
from shieldon.edge.google_address_groups import GoogleAddressGroups
from shieldon.edge.invalid_edge_setting import InvalidEdgeSetting

type Reported = list[tuple[str | None, str, str]]


def reporter(reported: Reported) -> Report:
    def report(e: Exception, name: str) -> None:
        reported.append((e.key if isinstance(e, InvalidEdgeSetting) else None, name, str(e)))

    return report


def test_builds_cloudflare_from_its_three_settings() -> None:
    edges = EdgeProviders.from_settings(
        FakeCloudflare(),
        {
            "cloudflare_api_token": f" {fake_cloudflare.TOKEN} ",
            "cloudflare_account_id": fake_cloudflare.ACCOUNT,
            "cloudflare_list_id": fake_cloudflare.LIST,
            "slack_webhook_url": "ignored",
        },
    )

    assert list(edges) == ["cloudflare"]
    assert isinstance(edges["cloudflare"], CloudflareIpList)
    assert edges["cloudflare"].read().count() == 0


def test_leaves_out_a_provider_without_settings_quietly() -> None:
    reported: Reported = []

    edges = EdgeProviders.from_settings(
        FakeCloudflare(),
        {"cloudflare_api_token": "", "cloudflare_list_id": None, "cloudflare_account_id": 42},
        reporter(reported),
    )

    assert edges == {}
    assert reported == []


@pytest.mark.parametrize(
    ("settings", "key"),
    [
        pytest.param(
            {
                "cloudflare_api_token": fake_cloudflare.TOKEN,
                "cloudflare_account_id": fake_cloudflare.ACCOUNT,
            },
            "cloudflare_list_id",
            id="no list",
        ),
        pytest.param(
            {
                "cloudflare_account_id": fake_cloudflare.ACCOUNT,
                "cloudflare_list_id": fake_cloudflare.LIST,
            },
            "cloudflare_api_token",
            id="no token",
        ),
        pytest.param(
            {
                "cloudflare_api_token": fake_cloudflare.TOKEN,
                "cloudflare_account_id": "acme",
                "cloudflare_list_id": fake_cloudflare.LIST,
            },
            "cloudflare_account_id",
            id="bad account",
        ),
    ],
)
def test_leaves_out_and_reports_a_provider_whose_settings_are_incomplete_or_malformed(
    settings: dict[str, object], key: str
) -> None:
    reported: Reported = []

    edges = EdgeProviders.from_settings(FakeCloudflare(), settings, reporter(reported))

    assert edges == {}
    assert len(reported) == 1
    assert reported[0][0] == key
    assert reported[0][1] == "cloudflare"
    assert fake_cloudflare.TOKEN not in reported[0][2]


def test_builds_providers_of_your_own_keeping_the_ones_that_work(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.ERROR, LOGGER.name)

    def broken() -> CloudflareIpList:
        msg = "The broken edge needs a key."
        raise InvalidEdgeSetting(msg, "broken_key")

    edges = EdgeProviders.build(
        {
            "broken": broken,
            "cloudflare": lambda: CloudflareIpList(
                FakeCloudflare(),
                fake_cloudflare.ACCOUNT,
                fake_cloudflare.LIST,
                fake_cloudflare.TOKEN,
            ),
        }
    )
    written = "\n".join(r.getMessage() for r in caplog.records if r.name == LOGGER.name)

    assert list(edges) == ["cloudflare"]
    assert (
        'Shieldon could not set up the edge provider "broken": The broken edge needs a key.'
        in written
    )


def test_builds_aws_waf_from_its_settings() -> None:
    api = FakeAwsWaf("CLOUDFRONT")

    edges = EdgeProviders.from_settings(
        api,
        {
            "aws_access_key_id": fake_aws_waf.KEY,
            "aws_secret_access_key": fake_aws_waf.SECRET,
            "aws_region": "us-east-1",
            "aws_scope": "cloudfront",
            "aws_ipv4_set_name": "shieldon-v4",
            "aws_ipv4_set_id": fake_aws_waf.V4_ID,
            "aws_ipv6_set_name": " ",
        },
    )

    assert list(edges) == ["aws"]
    assert isinstance(edges["aws"], AwsWafIpSets)
    assert edges["aws"].read().count() == 0
    assert edges["aws"].normalize(EdgeEntry("2001:db8::1")) is None


def test_builds_google_cloud_armor_from_a_json_key_or_the_path_of_one(tmp_path: Path) -> None:
    file = tmp_path / "gsa.json"
    file.write_text(fake_google_cloud.service_account_key())

    from_json = EdgeProviders.from_settings(
        FakeGoogleCloud(),
        {
            "google_credentials": fake_google_cloud.service_account_key(),
            "google_ipv4_group": "shieldon-v4",
        },
    )
    from_file = EdgeProviders.from_settings(
        FakeGoogleCloud(),
        {
            "google_credentials": str(file),
            "google_ipv6_group": "shieldon-v6",
            "google_project_id": "acme-prod",
            "google_location": "global",
        },
    )

    assert isinstance(from_json["google"], GoogleAddressGroups)
    assert from_json["google"].read().count() == 0
    assert from_file["google"].read().count() == 0


def test_builds_azure_waf_from_its_settings() -> None:
    settings = {
        "azure_tenant_id": fake_azure.TENANT,
        "azure_client_id": fake_azure.CLIENT,
        "azure_client_secret": fake_azure.SECRET,
        "azure_subscription_id": fake_azure.SUBSCRIPTION,
        "azure_resource_group": "rg-web",
    }

    front_door = EdgeProviders.from_settings(
        FakeAzure(),
        settings
        | {
            "azure_policy_name": "ShieldonPolicy",
            "azure_ipv6": True,
            "azure_match_variable": "RemoteAddr",
            "azure_max_rules": 20,
        },
    )
    gateway = EdgeProviders.from_settings(
        FakeAzure(front_door=False),
        settings
        | {
            "azure_policy_name": "shieldon-policy",
            "azure_policy_type": "Application_Gateway",
            "azure_rule_prefix": "Bans",
            "azure_first_priority": "50",
            "azure_max_rules": "5",
            "azure_values_per_rule": 600,
        },
    )

    assert isinstance(front_door["azure"], AzureWafPolicy)
    assert front_door["azure"].read().count() == 0
    assert front_door["azure"].normalize(EdgeEntry("2001:db8::1")) is not None
    assert front_door["azure"].batch_size() == 12_000
    assert gateway["azure"].read().count() == 0
    assert gateway["azure"].batch_size() == 3000


_AZURE = {
    "azure_tenant_id": fake_azure.TENANT,
    "azure_client_id": fake_azure.CLIENT,
    "azure_client_secret": fake_azure.SECRET,
    "azure_subscription_id": fake_azure.SUBSCRIPTION,
    "azure_resource_group": "rg",
    "azure_policy_name": "p",
}
_AWS = {
    "aws_access_key_id": fake_aws_waf.KEY,
    "aws_secret_access_key": fake_aws_waf.SECRET,
    "aws_region": "us-east-1",
}


@pytest.mark.parametrize(
    ("settings", "name", "key"),
    [
        pytest.param(
            {"aws_access_key_id": fake_aws_waf.KEY, "aws_region": "us-east-1"},
            "aws",
            "aws_secret_access_key",
            id="aws without secret",
        ),
        pytest.param(_AWS | {"aws_scope": "global"}, "aws", "aws_scope", id="aws bad scope"),
        pytest.param(_AWS, "aws", "aws_ipv4_set_name", id="aws without set"),
        pytest.param(
            {"google_ipv4_group": "shieldon-v4"},
            "google",
            "google_credentials",
            id="google without key",
        ),
        pytest.param(
            {"google_credentials": "/nonexistent/key.json", "google_ipv4_group": "shieldon-v4"},
            "google",
            "google_credentials",
            id="google missing file",
        ),
        pytest.param(
            {"google_credentials": "bad\0path", "google_ipv4_group": "shieldon-v4"},
            "google",
            "google_credentials",
            id="google path Python cannot open",
        ),
        pytest.param(
            {"azure_tenant_id": fake_azure.TENANT, "azure_client_id": fake_azure.CLIENT},
            "azure",
            "azure_client_secret",
            id="azure without secret",
        ),
        pytest.param(
            _AZURE | {"azure_policy_type": "cdn"},
            "azure",
            "azure_policy_type",
            id="azure bad type",
        ),
        pytest.param(
            _AZURE | {"azure_match_variable": "XFF"},
            "azure",
            "azure_match_variable",
            id="azure bad variable",
        ),
        pytest.param(
            _AZURE | {"azure_max_rules": "ten"},
            "azure",
            "azure_max_rules",
            id="azure bad number",
        ),
    ],
)
def test_leaves_out_and_reports_a_cloud_provider_whose_settings_are_incomplete_or_malformed(
    settings: dict[str, object], name: str, key: str
) -> None:
    reported: Reported = []

    edges = EdgeProviders.from_settings(FakeCloudflare(), settings, reporter(reported))

    assert edges == {}
    assert len(reported) == 1
    assert reported[0][0] == key
    assert reported[0][1] == name

    for secret in (fake_aws_waf.SECRET, fake_azure.SECRET, "PRIVATE KEY"):
        assert secret not in reported[0][2]


# -- Python-only cases ---------------------------------------------------------


def test_takes_a_number_only_where_php_does_and_a_boolean_nowhere() -> None:
    reported: Reported = []

    edges = EdgeProviders.from_settings(
        FakeAzure(),
        _AZURE
        | {
            "azure_resource_group": "rg-web",
            "azure_policy_name": "ShieldonPolicy",
            "azure_first_priority": True,
            "azure_ipv6": "Yes",
            "cloudflare_account_id": 7,
        },
        reporter(reported),
    )

    assert reported == []
    assert list(edges) == ["azure"]
    assert edges["azure"].normalize(EdgeEntry("2001:db8::1")) is not None


def test_reports_a_key_file_it_cannot_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    file = tmp_path / "gsa.json"
    file.write_text(fake_google_cloud.service_account_key())

    def unreadable(*args: object, **kwargs: object) -> str:
        msg = "Permission denied"
        raise PermissionError(msg)

    # As a file of another user's, without the chmod a root test runner ignores.
    monkeypatch.setattr(Path, "read_text", unreadable)
    reported: Reported = []

    edges = EdgeProviders.from_settings(
        FakeGoogleCloud(),
        {"google_credentials": str(file), "google_ipv4_group": "shieldon-v4"},
        reporter(reported),
    )

    assert edges == {}
    assert reported == [
        (
            "google_credentials",
            "google",
            "google_credentials must be a service account's JSON key or the path of a readable"
            " file holding it.",
        )
    ]
