import pytest

from shieldon.net.hostname import Hostname


@pytest.mark.parametrize(
    ("hostname", "domain", "expected"),
    [
        pytest.param("crawl-66-249-66-1.googlebot.com", "googlebot.com", True, id="subdomain"),
        pytest.param("crawl.googlebot.com", ".googlebot.com", True, id="leading dot in domain"),
        pytest.param("googlebot.com", "googlebot.com", True, id="the domain itself"),
        pytest.param("Crawl.GoogleBot.COM.", "googlebot.com", True, id="case and trailing dot"),
        pytest.param("evilgooglebot.com", "googlebot.com", False, id="look-alike suffix"),
        pytest.param(
            "googlebot.com.evil.example", "googlebot.com", False, id="domain as a label inside"
        ),
        pytest.param("", "googlebot.com", False, id="empty hostname"),
        pytest.param("googlebot.com", ".", False, id="empty domain"),
    ],
)
def test_matches_a_domain_and_its_subdomains_only(
    hostname: str, domain: str, expected: bool
) -> None:
    assert Hostname.is_within(hostname, domain) is expected


def test_normalizes_with_php_trim_and_ascii_case_only() -> None:
    assert Hostname.normalize(" \tHost.Example.\n") == "host.example"
    # PHP's strtolower() leaves non-ASCII letters alone.
    assert Hostname.normalize("ÄB.example") == "Äb.example"
