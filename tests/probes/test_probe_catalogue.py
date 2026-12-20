import re
import time

import pytest

from shieldon.http.request_path import RequestPath
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.invalid_probe_pattern import InvalidProbePattern
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.probes.probe_match import ProbeMatch


def probe_at(catalogue: ProbeCatalogue, raw: str) -> ProbeMatch | None:
    return catalogue.find(RequestPath.normalize(raw))


def test_finds_the_group_and_the_pattern_of_a_path_and_the_exception_that_lets_it_through() -> None:
    catalogue = ProbeCatalogue(
        {
            "custom": ["/old-admin/"],
            "dotfiles": ["**/.env", "**/.git/"],
            "wordpress": ["**/wp-login.php"],
        },
        ["/blog/wp-login.php"],
    )

    assert catalogue.find("/api/.env") == ProbeMatch("/api/.env", "dotfiles", "**/.env")
    assert catalogue.find("/old-admin/users") == ProbeMatch(
        "/old-admin/users", "custom", "/old-admin/"
    )
    blog = catalogue.find("/blog/wp-login.php")
    assert blog == ProbeMatch(
        "/blog/wp-login.php", "wordpress", "**/wp-login.php", "/blog/wp-login.php"
    )
    assert blog is not None
    assert not blog.is_probe()
    assert not catalogue.is_probe("/blog/wp-login.php")
    assert catalogue.is_probe("/wp-login.php")
    assert not catalogue.is_probe("/about")
    assert catalogue.find("/") is None
    assert catalogue.find("/about") is None
    assert catalogue.count() == 4


def test_tries_the_groups_in_their_order_so_the_first_that_matches_names_the_path() -> None:
    catalogue = ProbeCatalogue({"first": ["/*.php"], "second": ["/info.php"]})

    found = catalogue.find("/info.php")
    assert found is not None
    assert found.group == "first"


@pytest.mark.parametrize(
    "raw",
    [
        "/.env", "/%2eenv", "/%2Eenv", "//.env", "/./.env", "/x/../.env", "/.ENV", "/.env.",
        "/.env%20", "/.env..", "/.env%00.txt", "/x\\..\\.env", "/.env/",
    ],
)  # fmt: skip
def test_reads_every_spelling_of_a_probe_as_the_probe(raw: str) -> None:
    catalogue = ProbeCatalogue({"dotfiles": ["**/.env"]})

    found = probe_at(catalogue, raw)
    assert found is not None
    assert found.path == "/.env"


@pytest.mark.parametrize(
    "raw",
    [
        "/", "/robots.txt", "/favicon.ico", "/sitemap.xml", "/ads.txt", "/manifest.json",
        "/apple-touch-icon.png", "/.well-known/security.txt", "/.well-known/acme-challenge/abc",
        "/.well-known/appspecific/com.chrome.devtools.json", "/login", "/admin", "/admin/users",
        "/dashboard", "/api/users", "/api/v1/orders", "/blog/how-to-use-dotenv",
        "/docs/environment", "/wp-content/uploads/2019/05/photo.jpg", "/shop/backup-plans",
        "/settings", "/config", "/assets/app.js", "/build/assets/app-4f3a.css",
        "/storage/avatars/a.png", "/livewire/update", "/sanctum/csrf-cookie", "/up",
        "/shieldon", "/shieldon/challenge", "/index.php", "/downloads/report.zip",
        "/files/archive.tar.gz",
        # Ordinary words a site may use below its root.
        "/settings/backups", "/account/backup", "/tools/adminer", "/team/pma",
        "/products/actuator", "/docs/horizon",
    ],
)  # fmt: skip
def test_takes_no_legitimate_path_for_a_probe(raw: str) -> None:
    assert probe_at(ProbeCatalogue(DefaultCatalogue.groups()), raw) is None


@pytest.mark.parametrize(
    ("raw", "group"),
    [
        ("/.env", "dotfiles"), ("/laravel/.env.production", "dotfiles"),
        ("/.git/config", "dotfiles"), ("/.aws/credentials", "dotfiles"),
        ("/.DS_Store", "dotfiles"), ("/.svn/entries", "dotfiles"), ("/.htpasswd", "dotfiles"),
        ("/wp-login.php", "wordpress"), ("/blog/xmlrpc.php", "wordpress"),
        ("/wp-admin/setup-config.php", "wordpress"), ("/wp-config.php.bak", "wordpress"),
        ("/wp-includes/wlwmanifest.xml", "wordpress"),
        ("/wp-content/plugins/revslider/x", "wordpress"),
        ("/phpMyAdmin/index.php", "db_admin"), ("/pma/", "db_admin"),
        ("/adminer-4.8.1.php", "db_admin"),
        ("/phpinfo.php", "server_info"), ("/info.php", "server_info"),
        ("/server-status", "server_info"),
        ("/core/install.php", "cms"), ("/administrator/manifests/files/joomla.xml", "cms"),
        ("/app/etc/env.php", "cms"),
        ("/_ignition/execute-solution", "frameworks"), ("/telescope/requests", "frameworks"),
        ("/actuator/env", "frameworks"),
        ("/vendor/phpunit/phpunit/src/Util/PHP/eval-stdin.php", "frameworks"),
        ("/lib/phpunit/src/Util/PHP/eval-stdin.php", "frameworks"),
        ("/config.json", "config_files"), ("/config.php.bak", "config_files"),
        ("/web.config", "config_files"), ("/docker-compose.yml", "config_files"),
        ("/backup.sql", "backups"), ("/backups/db.tar", "backups"), ("/backup", "backups"),
        ("/db/dump.sql.gz", "backups"), ("/backup.zip", "backups"),
        ("/site.tar.gz", "backups"), ("/index.php.bak", "backups"),
        ("/shell.php", "webshells"), ("/wp-content/uploads/shell1.php", "webshells"),
        ("/uploads/c99.php", "webshells"), ("/alfa-rex.php", "webshells"),
        ("/boaform/admin/formLogin", "devices"), ("/cgi-bin/luci", "devices"),
        ("/HNAP1/", "devices"), ("/+CSCOE+/logon.html", "devices"),
        ("/owa/auth/logon.aspx", "devices"),
        ("/random.php", "php_files"), ("/default.aspx", "php_files"),
    ],
)  # fmt: skip
def test_takes_the_paths_scanners_try_for_probes_in_their_groups(raw: str, group: str) -> None:
    found = probe_at(ProbeCatalogue(DefaultCatalogue.GROUPS), raw)

    assert found is not None
    assert found.group == group


def test_compiles_the_shipped_catalogue_with_groups_named_as_the_settings_take_them() -> None:
    groups = DefaultCatalogue.GROUPS

    assert list(groups) == [
        "dotfiles", "wordpress", "db_admin", "server_info", "cms", "frameworks",
        "config_files", "backups", "webshells", "devices", "php_files",
    ]  # fmt: skip
    assert ProbeCatalogue(groups).count() == sum(len(patterns) for patterns in groups.values())
    assert DefaultCatalogue.OFF == (DefaultCatalogue.PHP_FILES,)
    assert "php_files" not in DefaultCatalogue.groups()
    some_off = DefaultCatalogue.groups(["dotfiles", "wordpress"])
    assert "php_files" in some_off
    assert "dotfiles" not in some_off


def test_compares_paths_by_segment_a_nul_ending_one_trailing_dots_and_spaces_dropped() -> None:
    # ... and a backslash read as a slash.
    assert ProbeCatalogue.segments("/A/./b//c/../D.. /e%00f") == ["a", "b", "d", "e%00f"]
    assert ProbeCatalogue.segments("/a/b\0c/...") == ["a", "b"]
    assert ProbeCatalogue.segments("/a\\b/../c") == ["a", "c"]
    assert ProbeCatalogue.segments("/../..") == []
    assert ProbeCatalogue.segments("/" + "a" * ProbeCatalogue.MAX_PATH) is None
    assert ProbeCatalogue({"g": ["/aaa/"]}).find("/" + "a" * ProbeCatalogue.MAX_PATH) is None


def test_counts_the_length_of_a_path_in_bytes() -> None:
    # 4096 two-byte characters are 8193 bytes with the slash: too long.
    assert ProbeCatalogue.segments("/" + "é" * 4096) is None
    assert ProbeCatalogue.segments("/" + "é" * 4095) == ["é" * 4095]


@pytest.mark.parametrize(
    ("groups", "exceptions", "message"),
    [
        pytest.param(
            {"Dotfiles": ["/.env"]}, [], '"Dotfiles" is not a probe group name',
            id="a name in capitals",
        ),
        pytest.param({3: ["/.env"]}, [], '"3" is not a probe group name', id="a number for a name"),
        pytest.param(
            {"g": [["/.env"]]}, [], "A probe pattern must be a string, array given.",
            id="a pattern that is not a string",
        ),
        pytest.param(
            {"g": [".env"]}, [], 'Probe pattern ".env" must start with', id="a bad pattern",
        ),
        pytest.param(
            {"g": ["/.env"]}, ["/a/../b"], 'may not hold a "." or ".." segment',
            id="a bad exception",
        ),
        pytest.param(
            {"g": ["/.env"] * (ProbeCatalogue.MAX_PATTERNS + 1)}, [],
            "at most 5000 patterns, 5001 given", id="too many patterns",
        ),
        pytest.param(
            {"g": ["/.env"]}, ["/.env"] * (ProbeCatalogue.MAX_PATTERNS + 1),
            "at most 5000 exceptions, 5001 given", id="too many exceptions",
        ),
    ],
)  # fmt: skip
def test_refuses_a_group_name_a_pattern_or_a_catalogue_that_does_not_fit(
    groups: dict[object, list[object]], exceptions: list[object], message: str
) -> None:
    with pytest.raises(InvalidProbePattern, match=re.escape(message)):
        ProbeCatalogue(groups, exceptions)


def test_stays_fast_on_a_long_path_of_many_segments() -> None:
    catalogue = ProbeCatalogue(DefaultCatalogue.GROUPS)
    path = "/phpmyadmin-x" * 600
    start = time.perf_counter()

    for _ in range(20):
        catalogue.find(path + "/abc")

    assert time.perf_counter() - start < 2.0


def _numbered() -> list[object]:
    return [f"/p{n}x" for n in range(1, ProbeCatalogue.MAX_PATTERNS + 2)]


@pytest.mark.parametrize(
    ("groups", "exceptions", "in_exceptions"),
    [
        pytest.param({"x": ["nope"]}, [], False, id="a pattern"),
        pytest.param({"x": _numbered()}, [], False, id="too many patterns"),
        pytest.param({}, ["nope"], True, id="an exception"),
        pytest.param({}, _numbered(), True, id="too many exceptions"),
    ],
)
def test_says_whether_a_pattern_or_an_exception_it_cannot_use_is_at_fault(
    groups: dict[object, list[object]], exceptions: list[object], in_exceptions: bool
) -> None:
    with pytest.raises(InvalidProbePattern) as error:
        ProbeCatalogue(groups, exceptions)

    assert error.value.in_exceptions is in_exceptions


def test_keeps_the_error_of_an_exception_as_its_cause() -> None:
    with pytest.raises(InvalidProbePattern) as error:
        ProbeCatalogue({}, ["nope"])

    cause = error.value.__cause__
    assert isinstance(cause, InvalidProbePattern)
    assert not cause.in_exceptions
    assert cause.as_exception_error().as_exception_error().in_exceptions
