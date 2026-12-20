import pytest

from shieldon.http.request_path import RequestPath
from shieldon.inspection.visitor import Visitor


@pytest.mark.parametrize(
    ("path", "route"),
    [
        pytest.param("/admin/users", "/admin/users", id="as it is"),
        pytest.param("/", "/", id="the root"),
        pytest.param("", "/", id="empty"),
        pytest.param("/%61dmin", "/admin", id="percent-encoded"),
        pytest.param("/%2561dmin", "/%61dmin", id="decoded once only"),
        pytest.param("/admin%2Fusers", "/admin/users", id="an encoded slash"),
        pytest.param("//admin///users", "/admin/users", id="doubled slashes"),
        pytest.param("/./admin/.", "/admin", id="a dot segment"),
        pytest.param("/x/../admin", "/admin", id="a parent segment"),
        pytest.param("/x/%2E%2E/admin", "/admin", id="an encoded parent segment"),
        pytest.param("/../../admin", "/admin", id="never above the root"),
        pytest.param("/admin/", "/admin", id="a trailing slash"),
        pytest.param("/admin?x=/y", "/admin", id="a query string"),
        pytest.param("/admin#top", "/admin", id="a fragment"),
        pytest.param("/a%3Fb", "/a?b", id="an encoded question mark stays"),
        pytest.param("/my%20page", "/my page", id="a space"),
        pytest.param("/100%", "/100%", id="a lone percent sign"),
    ],
)
def test_gives_the_path_the_application_routes(path: str, route: str) -> None:
    assert RequestPath.normalize(path) == route
    assert Visitor("192.0.2.1", path=path).normalized_path == route


@pytest.mark.parametrize(
    ("path", "routed"),
    [
        pytest.param("/admin/users", "/admin/users", id="as it is"),
        pytest.param("/", "/", id="the root"),
        pytest.param("", "/", id="empty"),
        pytest.param("/%61dmin", "/admin", id="percent-encoded"),
        pytest.param("/%2561dmin", "/%61dmin", id="decoded once only"),
        pytest.param("/admin/", "/admin", id="the trailing slash trimmed"),
        pytest.param("/admin//", "/admin", id="every trailing slash trimmed"),
        pytest.param("//admin", "//admin", id="a leading doubled slash kept"),
        pytest.param("/admin%2F", "/admin/", id="an encoded trailing slash kept"),
        pytest.param("/%2Fadmin", "//admin", id="an encoded leading slash kept"),
        pytest.param("/admin//users", "/admin//users", id="inner doubled slashes kept"),
        pytest.param("/webhooks/./x", "/webhooks/./x", id="a dot segment kept"),
        pytest.param("/x/../admin", "/x/../admin", id="a parent segment kept"),
        pytest.param(
            "/x/%2E%2E/admin", "/x/../admin", id="an encoded parent segment decoded, kept"
        ),
        pytest.param("/admin/?x=/y", "/admin", id="a query string"),
    ],
)
def test_gives_the_path_the_router_matches_with_dots_left_in(path: str, routed: str) -> None:
    assert RequestPath.routed(path) == routed
    assert Visitor("192.0.2.1", path=path).router_path == routed


def test_keeps_the_path_as_requested_next_to_both_readings() -> None:
    visitor = Visitor("192.0.2.1", path="/x/../%61dmin/")

    assert visitor.path == "/x/../%61dmin/"
    assert visitor.router_path == "/x/../admin"
    assert visitor.normalized_path == "/admin"


def test_decodes_as_rawurldecode_keeping_plus_signs_and_raw_bytes() -> None:
    assert RequestPath.routed("/a+b") == "/a+b"
    # A byte that is not UTF-8 survives as a surrogate escape.
    assert RequestPath.routed("/%FF").encode("utf-8", "surrogateescape") == b"/\xff"
