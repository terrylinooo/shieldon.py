import re

import pytest

from shieldon.probes.invalid_probe_pattern import InvalidProbePattern
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.probes.probe_pattern import ProbePattern


def probe_segments(path: str) -> list[str]:
    return ProbeCatalogue.segments(path) or []


def test_reads_a_pattern_from_the_root_at_any_depth_as_a_directory_in_lower_case() -> None:
    exact = ProbePattern.parse("/WP-Login.php")
    anywhere = ProbePattern.parse("**/.env")
    directory = ProbePattern.parse("/wp-admin/")

    assert exact.pattern == "/wp-login.php"
    assert not exact.anywhere
    assert not exact.directory
    assert exact.segments == ("wp-login.php",)
    assert exact.literal == "wp-login.php"
    assert anywhere.anywhere
    assert anywhere.segments == (".env",)
    assert directory.directory
    assert directory.segments == ("wp-admin",)
    assert ProbePattern.parse("**/*/vendor/phpunit/").literal == "vendor"
    assert ProbePattern.parse("/*.sql").literal is None


@pytest.mark.parametrize(
    ("pattern", "yes", "no"),
    [
        pytest.param(
            "/wp-login.php",
            ["/wp-login.php", "/WP-LOGIN.PHP"],
            ["/blog/wp-login.php", "/wp-login.php/x", "/wp-login.phps", "/"],
            id="exact, from the root",
        ),
        pytest.param(
            "**/.env",
            ["/.env", "/api/.env", "/a/b/c/.env"],
            ["/.env/x", "/.envy", "/x.env", "/.environment"],
            id="at any depth",
        ),
        pytest.param(
            "/wp-admin/",
            ["/wp-admin", "/wp-admin/", "/wp-admin/install.php"],
            ["/blog/wp-admin", "/wp-administrator"],
            id="a directory",
        ),
        pytest.param(
            "**/.git/",
            ["/.git", "/.git/config", "/app/.git/HEAD"],
            ["/.gitignore", "/git/config"],
            id="a directory at any depth",
        ),
        pytest.param(
            "/*.sql",
            ["/dump.sql", "/.sql"],
            ["/db/dump.sql", "/dump.sql.gz", "/dump.sqlite"],
            id="a star in a segment",
        ),
        pytest.param(
            "**/phpmyadmin*/",
            ["/phpmyadmin", "/phpMyAdmin-5.2.1/index.php", "/tools/phpmyadmin2/"],
            ["/my-phpmyadmin", "/php/myadmin"],
            id="a star at any depth",
        ),
        pytest.param(
            "**/vendor/phpunit/",
            ["/vendor/phpunit/phpunit/src/Util/PHP/eval-stdin.php", "/laravel/vendor/phpunit"],
            ["/vendor/phpunitx", "/phpunit/vendor"],
            id="several segments at any depth",
        ),
        pytest.param(
            "**/sites/default/settings.php",
            ["/sites/default/settings.php", "/drupal/sites/default/settings.php"],
            ["/sites/default/settings.php/x", "/default/settings.php"],
            id="several segments, a file",
        ),
    ],
)
def test_matches_the_path_it_names_and_no_other(
    pattern: str, yes: list[str], no: list[str]
) -> None:
    parsed = ProbePattern.parse(pattern)

    for path in yes:
        assert parsed.matches(probe_segments(path)), f"{pattern} should match {path}"

    for path in no:
        assert not parsed.matches(probe_segments(path)), f"{pattern} should not match {path}"


@pytest.mark.parametrize(
    ("pattern", "message"),
    [
        pytest.param(".env", 'must start with "/" or "**/"', id="no leading slash"),
        pytest.param("", "must start with", id="empty"),
        pytest.param("/", "must start with", id="the root alone"),
        pytest.param("/wp admin", "must start with", id="a space"),
        pytest.param("/%2eenv", "must start with", id="a percent sign"),
        pytest.param("/index.php?x", "must start with", id="a query"),
        pytest.param("/a//b", "must start with", id="an empty segment"),
        pytest.param("/" + "a" * 200, "at most 200 characters", id="too long"),
        pytest.param("/a/./b", 'may not hold a "." or ".." segment', id="a dot segment"),
        pytest.param("**/../etc", 'may not hold a "." or ".." segment', id="a dot-dot segment"),
        pytest.param("/a/**/b", 'nor "**" but at its start', id="stars inside"),
        pytest.param("/*", "at least 3 characters besides", id="every path"),
        pytest.param("**/*.a/", "at least 3 characters besides", id="almost every path"),
        pytest.param("/a*b*c*d*e*f*g*h*i*j", "at most 8 stars", id="too many stars"),
        # Paths are compared without trailing dots: it would never match.
        pytest.param("/files/report.", "may not end a segment with a dot", id="a trailing dot"),
        pytest.param("/files/.../x", "may not end a segment with a dot", id="dots alone"),
        pytest.param("**/backup*.", "may not end a segment with a dot", id="a star and a dot"),
        pytest.param("/café", "must start with", id="beyond ASCII"),
    ],
)
def test_refuses_a_pattern_that_does_not_fit(pattern: str, message: str) -> None:
    with pytest.raises(InvalidProbePattern, match=re.escape(message)):
        ProbePattern.parse(pattern)


def test_quotes_a_pattern_it_refuses_without_its_control_characters_cut_short() -> None:
    with pytest.raises(InvalidProbePattern, match=r'^Probe pattern "/a\?b"'):
        ProbePattern.parse("/a\nb")
    with pytest.raises(InvalidProbePattern, match=r'\.\.\." must start'):
        ProbePattern.parse(" x" * 60)


def test_cuts_a_quoted_pattern_by_bytes_never_inside_a_character() -> None:
    with pytest.raises(InvalidProbePattern) as error:
        ProbePattern.parse("é" * 50)

    # 77 bytes hold 38 two-byte characters; the half of the 39th is dropped.
    assert str(error.value).startswith('Probe pattern "' + "é" * 38 + '..."')


def test_is_built_by_its_constructor_as_by_parse() -> None:
    assert ProbePattern("/WP-Login.php") == ProbePattern.parse("/wp-login.php")
