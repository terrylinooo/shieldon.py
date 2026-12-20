import json
import os
import re
import stat
from pathlib import Path

import pytest

from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.edge_ranges import EdgeRanges
from shieldon.http.proxy_ranges import ProxyRanges
from shieldon.http.visitor_factory import VisitorFactory

SHIPPED = Path(__file__).resolve().parents[2] / "src" / "shieldon" / "http" / "ranges"


@pytest.fixture
def directory(tmp_path: Path) -> str:
    return str(tmp_path / "ranges")


def test_names_the_edges_google_also_as_gcp() -> None:
    assert TrustedEdge.from_name(" Cloudflare ") is TrustedEdge.CLOUDFLARE
    assert TrustedEdge.from_name("gcp") is TrustedEdge.GOOGLE
    assert TrustedEdge.CLOUDFLARE.header() == "CF-Connecting-IP"
    assert TrustedEdge.AZURE.header() == "X-Azure-SocketIP"
    assert TrustedEdge.AWS.header() == "X-Forwarded-For"
    assert TrustedEdge.GOOGLE.trailing_hops() == 1
    assert TrustedEdge.AWS.trailing_hops() == 0
    assert [edge.label() for edge in TrustedEdge] == [
        "Cloudflare",
        "Amazon CloudFront",
        "Google Cloud Load Balancing",
        "Azure Front Door",
    ]


def test_refuses_an_unknown_edge() -> None:
    with pytest.raises(
        ValueError, match='cloudflare, aws, google \\(or gcp\\) or azure, "akamai" given'
    ):
        TrustedEdge.from_name("akamai")


@pytest.mark.parametrize("edge", list(TrustedEdge))
def test_ships_every_edges_ranges_written_as_export_writes_them(edge: TrustedEdge) -> None:
    ranges = EdgeRanges.load(edge)
    file = EdgeRanges.file(edge, str(SHIPPED))

    assert ranges.ranges
    assert not ranges.refreshed
    assert ranges.problem is None
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", ranges.updated)
    assert EdgeRanges.export(edge, ranges.ranges, ranges.updated, ranges.source) == Path(
        file
    ).read_text(encoding="utf-8")


def test_ships_the_ranges_google_documents_for_its_load_balancers() -> None:
    assert EdgeRanges.load(TrustedEdge.GOOGLE).ranges == (
        "35.191.0.0/16",
        "130.211.0.0/22",
        "2600:2d00:1:1::/64",
    )


def test_reads_cloudflares_api_answer_and_its_plain_list() -> None:
    api = json.dumps(
        {
            "result": {
                "ipv4_cidrs": ["173.245.48.0/20", "103.21.244.0/22"],
                "ipv6_cidrs": ["2400:cb00::/32"],
            },
            "success": True,
        }
    )

    assert EdgeRanges.parse(TrustedEdge.CLOUDFLARE, api) == [
        "103.21.244.0/22",
        "173.245.48.0/20",
        "2400:cb00::/32",
    ]
    assert EdgeRanges.parse(TrustedEdge.CLOUDFLARE, "173.245.48.0/20\n2400:cb00::/32\n") == [
        "173.245.48.0/20",
        "2400:cb00::/32",
    ]


def test_reads_the_cloudfront_origin_facing_ranges_of_ip_ranges_json() -> None:
    document = json.dumps(
        {
            "syncToken": "1",
            "createDate": "2026-12-11-04-37-05",
            "prefixes": [
                {"ip_prefix": "13.32.0.0/15", "service": "CLOUDFRONT"},
                {"ip_prefix": "15.158.0.0/16", "service": "CLOUDFRONT_ORIGIN_FACING"},
                {"ip_prefix": "15.158.0.0/16", "service": "CLOUDFRONT_ORIGIN_FACING"},
                "odd",
            ],
            "ipv6_prefixes": [
                {"ipv6_prefix": "2600:9000:2000::/38", "service": "CLOUDFRONT_ORIGIN_FACING"}
            ],
        }
    )

    assert EdgeRanges.parse(TrustedEdge.AWS, document) == ["15.158.0.0/16", "2600:9000:2000::/38"]


def test_reads_the_azurefrontdoor_backend_tag_of_the_service_tags_file() -> None:
    document = json.dumps(
        {
            "changeNumber": 430,
            "values": [
                {
                    "name": "AzureFrontDoor.Frontend",
                    "properties": {"addressPrefixes": ["4.0.0.0/24"]},
                },
                {
                    "name": "AzureFrontDoor.Backend",
                    "properties": {"addressPrefixes": ["13.73.248.8/29", "2603:1000:4::600/123"]},
                },
            ],
        }
    )

    assert EdgeRanges.parse(TrustedEdge.AZURE, document) == [
        "13.73.248.8/29",
        "2603:1000:4::600/123",
    ]


def test_reads_json_objects_as_php_arrays() -> None:
    # PHP arrays are both lists and maps: a provider's list keyed by numbers still reads.
    document = json.dumps({"result": {"ipv4_cidrs": {"0": "173.245.48.0/20", "1": 7}}})

    assert EdgeRanges.parse(TrustedEdge.CLOUDFLARE, document) == ["173.245.48.0/20"]
    with pytest.raises(ValueError, match="No Cloudflare range was found"):
        EdgeRanges.parse(TrustedEdge.CLOUDFLARE, '["173.245.48.0/20"]')


@pytest.mark.parametrize(
    ("edge", "body", "message"),
    [
        pytest.param(TrustedEdge.AWS, "{}", "No Amazon CloudFront range was found.", id="nothing"),
        pytest.param(
            TrustedEdge.AZURE,
            '{"values":[]}',
            "No Azure Front Door range was found.",
            id="no Azure tag",
        ),
        pytest.param(TrustedEdge.CLOUDFLARE, "  ", "No Cloudflare range was found.", id="empty"),
        pytest.param(
            TrustedEdge.CLOUDFLARE, "html", "not a valid IP address or CIDR range", id="not a range"
        ),
        pytest.param(
            TrustedEdge.CLOUDFLARE,
            "0.0.0.0/0",
            '"0.0.0.0/0" is wider than any Cloudflare range.',
            id="too wide",
        ),
        pytest.param(TrustedEdge.CLOUDFLARE, "2000::/3", "wider than any", id="too wide v6"),
        pytest.param(TrustedEdge.GOOGLE, "{}", "Google publishes no list", id="Google"),
    ],
)
def test_refuses_a_file_that_is_not_the_providers_or_a_range_it_would_never_publish(
    edge: TrustedEdge, body: str, message: str
) -> None:
    with pytest.raises(ValueError, match=re.escape(message)):
        EdgeRanges.parse(edge, body)


def test_refuses_more_ranges_than_any_provider_has() -> None:
    lines = "\n".join(f"10.{i // 256}.{i % 256}.0/24" for i in range(EdgeRanges.MAX_RANGES + 1))

    with pytest.raises(ValueError, match="More than 10000 Cloudflare ranges"):
        EdgeRanges.parse(TrustedEdge.CLOUDFLARE, lines)


def test_writes_refreshed_ranges_that_load_prefers(directory: str) -> None:
    file = EdgeRanges.write(
        TrustedEdge.CLOUDFLARE,
        ["198.41.128.0/17", "173.245.48.0/20"],
        "2026-12-12",
        "https://api.cloudflare.com/client/v4/ips",
        directory,
    )
    ranges = EdgeRanges.load(TrustedEdge.CLOUDFLARE, directory)

    assert file == directory + os.sep + "cloudflare.json"
    assert stat.S_IMODE(os.stat(file).st_mode) == 0o640
    assert ranges.ranges == ("173.245.48.0/20", "198.41.128.0/17")
    assert ranges.updated == "2026-12-12"
    assert ranges.refreshed
    assert not EdgeRanges.load(TrustedEdge.AWS, directory).refreshed
    assert not EdgeRanges.load(TrustedEdge.AWS, "").refreshed
    assert list(Path(directory).glob(".edge-ranges-*")) == []


@pytest.mark.parametrize(
    "contents",
    [
        pytest.param("7", id="not a list"),
        pytest.param('{"updated": "x", "source": "y", "ranges": ["nope"]}', id="a bad range"),
        pytest.param('{"updated": "x", "source": "y"}', id="no ranges"),
        pytest.param("{not json", id="not JSON"),
        pytest.param(b"\xff", id="not UTF-8"),
    ],
)
def test_falls_back_to_the_shipped_ranges_and_says_why_when_a_refreshed_file_is_broken(
    directory: str, contents: str | bytes
) -> None:
    os.mkdir(directory)
    path = Path(directory, "aws.json")
    if isinstance(contents, bytes):
        path.write_bytes(contents)
    else:
        path.write_text(contents, encoding="utf-8")

    ranges = EdgeRanges.load(TrustedEdge.AWS, directory)

    assert not ranges.refreshed
    assert ranges.ranges == EdgeRanges.load(TrustedEdge.AWS).ranges
    assert ranges.problem is not None
    assert f"{path} could not be used (" in ranges.problem
    assert "the ranges Shieldon ships are used instead" in ranges.problem


def test_keeps_refreshed_ranges_as_a_dict_for_a_shared_store_checked_again_as_they_are_read() -> (
    None
):
    data = EdgeRanges.to_dict(
        TrustedEdge.CLOUDFLARE,
        ["198.41.128.0/17", "173.245.48.0/20"],
        "2026-12-12",
        "https://api.cloudflare.com/client/v4/ips",
    )
    ranges = EdgeRanges.from_dict(TrustedEdge.CLOUDFLARE, data)

    assert data == {
        "updated": "2026-12-12",
        "source": "https://api.cloudflare.com/client/v4/ips",
        "ranges": ["173.245.48.0/20", "198.41.128.0/17"],
    }
    assert list(ranges.ranges) == data["ranges"]
    assert ranges.refreshed
    assert EdgeRanges.shipped(TrustedEdge.AWS, "why").problem == "why"
    assert EdgeRanges.shipped(TrustedEdge.AWS) == EdgeRanges.load(TrustedEdge.AWS)


def test_keeps_when_an_administrator_edited_the_ranges() -> None:
    data = EdgeRanges.to_dict(
        TrustedEdge.CLOUDFLARE,
        ["173.245.48.0/20"],
        "2026-12-12",
        "https://api.cloudflare.com/client/v4/ips",
        "2026-12-13",
    )
    ranges = EdgeRanges.from_dict(TrustedEdge.CLOUDFLARE, data)

    assert data.get("edited") == "2026-12-13"
    assert ranges.edited == "2026-12-13"
    assert EdgeRanges.from_dict(TrustedEdge.CLOUDFLARE, {**data, "edited": 7}).edited is None
    assert EdgeRanges.shipped(TrustedEdge.CLOUDFLARE).edited is None


def test_takes_a_public_range_added_by_hand_in_canonical_form() -> None:
    assert EdgeRanges.manual(TrustedEdge.CLOUDFLARE, " 104.16.0.1/13 ") == "104.16.0.0/13"
    assert EdgeRanges.manual(TrustedEdge.AWS, "2600:9000::1") == "2600:9000::1/128"


@pytest.mark.parametrize(
    ("entry", "message"),
    [
        pytest.param("0.0.0.0/0", "is wider than any Cloudflare range", id="every address"),
        pytest.param("8.0.0.0/7", "is wider than any Cloudflare range", id="too wide"),
        pytest.param(
            "10.1.0.0/16",
            '"10.1.0.0/16" is a private or special-purpose range (10.0.0.0/8)',
            id="private",
        ),
        pytest.param("::1", "is a private or special-purpose range (::1/128)", id="loopback"),
        pytest.param(
            "172.0.0.0/8",
            "is a private or special-purpose range (172.16.0.0/12)",
            id="covers a private range",
        ),
        pytest.param("nope", "is not a valid IP address or CIDR range", id="not a range"),
    ],
)
def test_refuses_a_range_added_by_hand_that_no_edge_connects_from(entry: str, message: str) -> None:
    with pytest.raises(ValueError, match=re.escape(message)):
        EdgeRanges.manual(TrustedEdge.CLOUDFLARE, entry)


@pytest.mark.parametrize(
    "data",
    [
        pytest.param(False, id="not a dict"),
        pytest.param({"source": "y", "ranges": ["173.245.48.0/20"]}, id="no date"),
        pytest.param({"updated": "x", "source": "y", "ranges": []}, id="no ranges"),
    ],
)
def test_refuses_a_dict_that_does_not_hold_valid_ranges(data: object) -> None:
    with pytest.raises(ValueError):  # noqa: PT011 -- each case has its own message
        EdgeRanges.from_dict(TrustedEdge.CLOUDFLARE, data)


def test_says_when_the_ranges_cannot_be_written(directory: str) -> None:
    Path(directory).write_text("a file, not a directory", encoding="utf-8")

    with pytest.raises(RuntimeError, match="could not be created"):
        EdgeRanges.write(TrustedEdge.CLOUDFLARE, ["173.245.48.0/20"], "x", "y", directory)


def test_says_when_the_file_cannot_be_written(directory: str) -> None:
    os.makedirs(directory + "/cloudflare.json")

    with pytest.raises(RuntimeError, match=r"cloudflare\.json could not be written\."):
        EdgeRanges.write(TrustedEdge.CLOUDFLARE, ["173.245.48.0/20"], "x", "y", directory)


def test_leaves_no_temporary_file_when_the_rename_fails(
    directory: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(source: str, target: str) -> None:
        raise PermissionError(target)

    monkeypatch.setattr(os, "replace", refuse)

    with pytest.raises(RuntimeError, match="could not be written"):
        EdgeRanges.write(TrustedEdge.CLOUDFLARE, ["173.245.48.0/20"], "x", "y", directory)

    assert os.listdir(directory) == []


def test_says_when_the_directory_cannot_be_made(
    directory: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(name: str, mode: int, exist_ok: bool) -> None:
        raise PermissionError(name)

    monkeypatch.setattr(os, "makedirs", refuse)

    with pytest.raises(RuntimeError, match="could not be created"):
        EdgeRanges.write(TrustedEdge.CLOUDFLARE, ["173.245.48.0/20"], "x", "y", directory)


def test_finds_the_source_of_each_edge_that_publishes_one() -> None:
    assert EdgeRanges.load(TrustedEdge.CLOUDFLARE).source == EdgeRanges.SOURCES["cloudflare"]
    assert EdgeRanges.load(TrustedEdge.AWS).source == EdgeRanges.SOURCES["aws"]
    assert EdgeRanges.load(TrustedEdge.AZURE).source == EdgeRanges.AZURE_DOWNLOAD


def test_reads_the_client_from_each_edges_header_only_from_the_edges_own_ranges() -> None:
    cloudflare = VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE)
    azure = VisitorFactory.for_edge(TrustedEdge.AZURE)
    front_door = EdgeRanges.load(TrustedEdge.AZURE).ranges[0].split("/")[0]

    assert (
        cloudflare.client_ip_from(
            "173.245.48.1", {"cf-connecting-ip": "8.8.8.8", "x-forwarded-for": "1.1.1.1"}
        )
        == "8.8.8.8"
    )
    assert cloudflare.client_ip_from("8.8.4.4", {"cf-connecting-ip": "1.1.1.1"}) == "8.8.4.4"
    assert (
        azure.client_ip_from(
            front_door, {"x-azure-socketip": "8.8.8.8", "x-azure-clientip": "1.1.1.1"}
        )
        == "8.8.8.8"
    )


def test_reads_the_edges_header_from_a_proxy_on_a_unix_socket_when_told() -> None:
    headers = {"cf-connecting-ip": "8.8.8.8"}

    assert VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE).client_ip_from("", headers) == ""
    assert (
        VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE, trust_unix_socket=True).client_ip_from(
            "", headers
        )
        == "8.8.8.8"
    )


def test_walks_cloudfront_and_a_load_balancer_of_your_own() -> None:
    aws = VisitorFactory.for_edge(TrustedEdge.AWS, proxies=["10.0.0.0/16"])
    edge_ip = EdgeRanges.load(TrustedEdge.AWS).ranges[0].split("/")[0]

    assert (
        aws.client_ip_from("10.0.3.7", {"x-forwarded-for": f"6.6.6.6, 8.8.8.8, {edge_ip}"})
        == "8.8.8.8"
    )
    assert aws.client_ip_from(edge_ip, {"x-forwarded-for": "6.6.6.6, 8.8.8.8"}) == "8.8.8.8"


def test_skips_the_address_googles_load_balancer_appends() -> None:
    google = VisitorFactory.for_edge(
        TrustedEdge.GOOGLE, ProxyRanges(TrustedEdge.GOOGLE, ("35.191.0.0/16",), "x", "y")
    )

    assert (
        google.client_ip_from("35.191.1.2", {"x-forwarded-for": "6.6.6.6, 8.8.8.8, 34.120.0.9"})
        == "8.8.8.8"
    )
    assert google.client_ip_from("35.191.1.2", {"x-forwarded-for": "34.120.0.9"}) == "35.191.1.2"
    assert google.client_ip_from("9.9.9.9", {"x-forwarded-for": "8.8.8.8, 34.120.0.9"}) == "9.9.9.9"


def test_skips_the_trailing_entries_only_after_a_proxy_that_appends_them() -> None:
    factory = VisitorFactory(
        ["10.0.0.0/8", "35.191.0.0/16"], "X-Forwarded-For", 1, ["35.191.0.0/16"]
    )
    every_proxy = VisitorFactory(["10.0.0.0/8"], "X-Forwarded-For", 1)

    assert (
        factory.client_ip_from(
            "10.1.2.3", {"x-forwarded-for": "6.6.6.6, 8.8.8.8, 34.1.1.1, 35.191.0.9"}
        )
        == "8.8.8.8"
    )
    assert factory.client_ip_from("10.1.2.3", {"x-forwarded-for": "8.8.8.8"}) == "8.8.8.8"
    assert (
        every_proxy.client_ip_from("10.1.2.3", {"x-forwarded-for": "8.8.8.8, 10.9.9.9"})
        == "8.8.8.8"
    )


@pytest.mark.parametrize("hops", [-1, 11])
def test_refuses_trailing_hops_out_of_range(hops: int) -> None:
    with pytest.raises(ValueError, match="between 0 and 10"):
        VisitorFactory([], "X-Forwarded-For", hops)
