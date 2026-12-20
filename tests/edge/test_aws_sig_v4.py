"""AwsSigV4Test.php: AWS Signature Version 4, against the test suite AWS publishes.

The suite as kept in
https://github.com/awslabs/aws-c-auth/tree/main/tests/aws-signing-test-suite/v4
(get-vanilla, post-vanilla, get-vanilla-query-order-key-case,
post-header-key-sort, get-vanilla-with-session-token and
post-x-www-form-urlencoded): the credentials, Region, service and time of
every case, its request, and the canonical request and signature it expects.
"""

import pickle
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

from shieldon.edge.aws_sig_v4 import AwsSigV4
from shieldon.edge.invalid_edge_setting import InvalidEdgeSetting

SIGV4_KEY = "AKIDEXAMPLE"
SIGV4_SECRET = "wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY"  # noqa: S105 - AWS's test secret
SIGV4_TIME = datetime(2015, 8, 30, 12, 36, tzinfo=UTC)
EMPTY_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
SESSION_TOKEN = "6e86291e8372ff2a2260956d9b8aae1d763fbf315fa00fa31553b73ebf194267"  # noqa: S105


def sigv4(token: str | None = None) -> AwsSigV4:
    return AwsSigV4(SIGV4_KEY, SIGV4_SECRET, "us-east-1", "service", token)


@pytest.mark.parametrize(
    ("method", "url", "headers", "body", "token", "canonical", "signed_headers", "signature"),
    [
        pytest.param(
            "GET",
            "https://example.amazonaws.com/",
            {},
            "",
            None,
            "GET\n/\n\nhost:example.amazonaws.com\nx-amz-date:20150830T123600Z\n\n"
            "host;x-amz-date\n" + EMPTY_SHA256,
            "host;x-amz-date",
            "5fa00fa31553b73ebf1942676e86291e8372ff2a2260956d9b8aae1d763fbf31",
            id="get-vanilla",
        ),
        pytest.param(
            "POST",
            "https://example.amazonaws.com/",
            {},
            "",
            None,
            "POST\n/\n\nhost:example.amazonaws.com\nx-amz-date:20150830T123600Z\n\n"
            "host;x-amz-date\n" + EMPTY_SHA256,
            "host;x-amz-date",
            "5da7c1a2acd57cee7505fc6676e4e544621c30862966e37dddb68e92efbe5d6b",
            id="post-vanilla",
        ),
        pytest.param(
            "GET",
            "https://example.amazonaws.com/?Param2=value2&Param1=value1",
            {},
            "",
            None,
            "GET\n/\nParam1=value1&Param2=value2\nhost:example.amazonaws.com\n"
            "x-amz-date:20150830T123600Z\n\nhost;x-amz-date\n" + EMPTY_SHA256,
            "host;x-amz-date",
            "b97d918cfa904a5beff61c982a1b6f458b799221646efd99d3219ec94cdf2500",
            id="get-vanilla-query-order-key-case",
        ),
        pytest.param(
            "POST",
            "https://example.amazonaws.com/",
            {"My-Header1": "value1"},
            "",
            None,
            "POST\n/\n\nhost:example.amazonaws.com\nmy-header1:value1\n"
            "x-amz-date:20150830T123600Z\n\nhost;my-header1;x-amz-date\n" + EMPTY_SHA256,
            "host;my-header1;x-amz-date",
            "c5410059b04c1ee005303aed430f6e6645f61f4dc9e1461ec8f8916fdf18852c",
            id="post-header-key-sort",
        ),
        pytest.param(
            "GET",
            "https://example.amazonaws.com/",
            {},
            "",
            SESSION_TOKEN,
            "GET\n/\n\nhost:example.amazonaws.com\nx-amz-date:20150830T123600Z\n"
            f"x-amz-security-token:{SESSION_TOKEN}\n\n"
            "host;x-amz-date;x-amz-security-token\n" + EMPTY_SHA256,
            "host;x-amz-date;x-amz-security-token",
            "07ec1639c89043aa0e3e2de82b96708f198cceab042d4a97044c66dd9f74e7f8",
            id="get-vanilla-with-session-token",
        ),
        # The suite signs the body's hash as a header in this case.
        pytest.param(
            "POST",
            "https://example.amazonaws.com/",
            {
                "Content-Type": "application/x-www-form-urlencoded",
                "Content-Length": "13",
                "X-Amz-Content-Sha256": (
                    "9095672bbd1f56dfc5b65f3e153adc8731a4a654192329106275f4c7b24d0b6e"
                ),
            },
            "Param1=value1",
            None,
            "POST\n/\n\ncontent-length:13\ncontent-type:application/x-www-form-urlencoded\n"
            "host:example.amazonaws.com\n"
            "x-amz-content-sha256:9095672bbd1f56dfc5b65f3e153adc8731a4a654192329106275f4c7b24d0b6e\n"
            "x-amz-date:20150830T123600Z\n\n"
            "content-length;content-type;host;x-amz-content-sha256;x-amz-date\n"
            "9095672bbd1f56dfc5b65f3e153adc8731a4a654192329106275f4c7b24d0b6e",
            "content-length;content-type;host;x-amz-content-sha256;x-amz-date",
            "d3875051da38690788ef43de4db0d8f280229d82040bfac253562e56c3f20e0b",
            id="post-x-www-form-urlencoded",
        ),
    ],
)
def test_signs_the_aws_test_suite_requests(
    method: str,
    url: str,
    headers: dict[str, str],
    body: str,
    token: str | None,
    canonical: str,
    signed_headers: str,
    signature: str,
) -> None:
    signed = sigv4(token).sign(method, url, headers, body, SIGV4_TIME)
    unsigned = {name: value for name, value in signed.items() if name != "Authorization"}

    assert AwsSigV4.canonical_request(method, url, unsigned, body) == (canonical, signed_headers)
    assert signed["X-Amz-Date"] == "20150830T123600Z"
    assert signed["Authorization"] == (
        "AWS4-HMAC-SHA256 Credential=AKIDEXAMPLE/20150830/us-east-1/service/aws4_request, "
        f"SignedHeaders={signed_headers}, Signature={signature}"
    )


def test_signs_in_utc_whatever_the_time_zone_of_the_clock() -> None:
    taipei = datetime(2015, 8, 30, 20, 36, tzinfo=ZoneInfo("Asia/Taipei"))

    assert (
        sigv4()
        .sign("GET", "https://example.amazonaws.com/", {}, "", taipei)["Authorization"]
        .endswith("Signature=5fa00fa31553b73ebf1942676e86291e8372ff2a2260956d9b8aae1d763fbf31")
    )


def test_builds_the_canonical_form_of_paths_queries_ports_and_header_values() -> None:
    canonical, _ = AwsSigV4.canonical_request(
        "get",
        "https://Example.com:8443/a b/%20c?b=2&a=x y&a=1&flag",
        {"X-Spaced": "  one   two  "},
        "",
    )

    assert canonical.split("\n") == [
        "GET",
        "/a%20b/%2520c",
        "a=1&a=x%20y&b=2&flag=",
        "host:example.com:8443",
        "x-spaced:one two",
        "",
        "host;x-spaced",
        EMPTY_SHA256,
    ]

    bare, _ = AwsSigV4.canonical_request("GET", "http:///example.com", {}, "")

    assert bare.split("\n") == ["GET", "/", "", "", "", EMPTY_SHA256]


@pytest.mark.parametrize(
    ("args", "key"),
    [
        pytest.param(("AKID-1", SIGV4_SECRET, "us-east-1", "wafv2"), "aws_access_key_id", id="key"),
        pytest.param(
            (SIGV4_KEY, "se cret", "us-east-1", "wafv2"),
            "aws_secret_access_key",
            id="secret with a space",
        ),
        pytest.param(
            (SIGV4_KEY, SIGV4_SECRET, "us-east-1", "wafv2", "se cret"),
            "aws_session_token",
            id="session token with a space",
        ),
        pytest.param((SIGV4_KEY, SIGV4_SECRET, "US East", "wafv2"), "aws_region", id="region"),
        pytest.param((SIGV4_KEY, SIGV4_SECRET, "us-east-1", "WAF v2"), None, id="service"),
    ],
)
def test_refuses_malformed_credentials_without_quoting_a_secret(
    args: tuple[str, ...], key: str | None
) -> None:
    with pytest.raises(InvalidEdgeSetting) as raised:
        AwsSigV4(*args)

    assert raised.value.key == key
    assert "se cret" not in str(raised.value)


def test_keeps_the_secret_key_and_session_token_out_of_var_dump_and_serialize() -> None:
    signer = sigv4("session-token-value")
    shown = repr(signer) + repr([getattr(signer, name) for name in AwsSigV4.__slots__])

    assert SIGV4_SECRET not in shown
    assert "session-token-value" not in shown
    assert "[redacted]" in shown

    with pytest.raises(TypeError):
        pickle.dumps(signer)


# -- Python-only cases ---------------------------------------------------------


def test_signs_the_host_of_an_ipv6_address_and_takes_a_host_header_given() -> None:
    canonical, _ = AwsSigV4.canonical_request("GET", "https://[2001:DB8::1]:8443/", {}, "")

    assert "host:[2001:db8::1]:8443" in canonical.split("\n")

    given, _ = AwsSigV4.canonical_request("GET", "https://a.example/", {"Host": "b.example"}, "")

    assert "host:b.example" in given.split("\n")


def test_signs_no_host_for_a_url_with_a_bad_port() -> None:
    canonical, signed = AwsSigV4.canonical_request("GET", "https://a.example:99999/x", {}, "")

    assert canonical.split("\n")[1] == "/"
    assert signed == ""
