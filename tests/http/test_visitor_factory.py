from collections.abc import Callable

import pytest

from shieldon.http.visitor_factory import VisitorFactory, _url_path
from shieldon.inspection.visitor import Visitor


def server(**extra: object) -> dict[str, object]:
    return {
        "REMOTE_ADDR": "203.0.113.10",
        "REQUEST_METHOD": "post",
        "REQUEST_URI": "/login?next=%2F#top",
        "HTTP_USER_AGENT": "Mozilla/5.0",
        "HTTP_ACCEPT_LANGUAGE": "en",
        "CONTENT_TYPE": "text/plain",
        "PHP_SELF": "/index.php",
        "argv": ["ignored"],
        **extra,
    }


def test_builds_a_visitor_from_server_params() -> None:
    visitor = VisitorFactory().from_server_params(server(), "sess-1")

    assert visitor.ip == "203.0.113.10"
    assert visitor.user_agent == "Mozilla/5.0"
    assert visitor.method == "POST"
    assert visitor.path == "/login"
    assert visitor.session_id == "sess-1"
    assert visitor.header("Accept-Language") == "en"
    assert visitor.header("content-type") == "text/plain"
    assert visitor.header("php-self") is None


def test_builds_a_visitor_from_a_wsgi_environ() -> None:
    environ: dict[object, object] = {"wsgi.input": object(), 7: "int key"}
    environ.update(server(REQUEST_URI="/from-environ"))

    visitor = VisitorFactory().from_wsgi_environ(environ)

    assert visitor.path == "/from-environ"
    assert visitor.session_id is None
    assert visitor.header("accept-language") == "en"


def test_reads_the_raw_path_a_wsgi_server_gives_or_encodes_path_info_back() -> None:
    factory = VisitorFactory()
    base = {"REMOTE_ADDR": "192.0.2.1"}

    assert factory.from_wsgi_environ({**base, "RAW_URI": "/a%2Fb?x"}).path == "/a%2Fb"
    assert factory.from_wsgi_environ({**base, "RAW_URI": "/raw", "REQUEST_URI": "/uri"}).path == (
        "/uri"
    )
    # PATH_INFO arrives decoded, as latin-1 "bytes in a str" (PEP 3333).
    assert (
        factory.from_wsgi_environ(
            {**base, "SCRIPT_NAME": "/app", "PATH_INFO": "/my page/\xc3\xa9"}
        ).path
        == "/app/my%20page/%C3%A9"
    )
    assert factory.from_wsgi_environ(base).path == "/"


def test_keeps_a_lone_surrogate_from_a_server_that_breaks_pep_3333() -> None:
    # A server that decoded the target with surrogatepass: no latin-1, no
    # surrogateescape. The path must still be read, never raise.
    factory = VisitorFactory()
    base = {"REMOTE_ADDR": "192.0.2.1"}

    assert factory.from_wsgi_environ({**base, "RAW_URI": "/a\ud800b"}).path == "/a%ED%A0%80b"
    assert factory.from_wsgi_environ({**base, "PATH_INFO": "/a\ud800b"}).path == "/a%ED%A0%80b"


def test_defaults_the_method_and_path_and_handles_absolute_form_targets() -> None:
    factory = VisitorFactory()

    assert factory.from_server_params({"REMOTE_ADDR": "192.0.2.1"}).path == "/"
    assert factory.from_server_params({"REMOTE_ADDR": "192.0.2.1"}).method == "GET"
    assert (
        factory.from_server_params(
            {"REMOTE_ADDR": "192.0.2.1", "REQUEST_URI": "http://example.com/a/b?c"}
        ).path
        == "/a/b"
    )
    assert (
        factory.from_server_params({"REMOTE_ADDR": "192.0.2.1", "REQUEST_URI": "?x=1"}).path == "/"
    )
    assert (
        factory.from_server_params({"REMOTE_ADDR": "192.0.2.1", "REQUEST_URI": "http://x"}).path
        == "/"
    )
    assert (
        factory.from_server_params({"REMOTE_ADDR": "192.0.2.1", "REQUEST_URI": "http://[x/y"}).path
        == "/y"  # as parse_url() reads it
    )
    assert (
        factory.from_server_params({"REMOTE_ADDR": "192.0.2.1", "REQUEST_URI": "relative"}).path
        == "/relative"
    )


@pytest.mark.parametrize(
    "params",
    [
        pytest.param({}, id="missing"),
        pytest.param({"REMOTE_ADDR": "localhost"}, id="garbage"),
        pytest.param({"REMOTE_ADDR": ["192.0.2.1"]}, id="not a string"),
    ],
)
def test_fails_when_there_is_no_usable_client_address(params: dict[str, object]) -> None:
    with pytest.raises(ValueError, match="is not a valid IP address"):
        VisitorFactory().from_server_params(params)


def test_ignores_forwarding_headers_from_untrusted_clients() -> None:
    visitor = VisitorFactory(["10.0.0.0/8"]).from_server_params(
        server(HTTP_X_FORWARDED_FOR="1.1.1.1")
    )

    assert visitor.ip == "203.0.113.10"


def test_ignores_forwarding_headers_when_no_proxy_is_trusted() -> None:
    visitor = VisitorFactory().from_server_params(
        server(REMOTE_ADDR="10.0.0.1", HTTP_X_FORWARDED_FOR="1.1.1.1")
    )

    assert visitor.ip == "10.0.0.1"


def test_takes_the_client_from_a_trusted_proxy() -> None:
    visitor = VisitorFactory(["10.0.0.0/8"]).from_server_params(
        server(REMOTE_ADDR="10.0.0.1", HTTP_X_FORWARDED_FOR="198.51.100.7")
    )

    assert visitor.ip == "198.51.100.7"


@pytest.mark.parametrize("peer", ["", "unix:/run/app.sock"])
def test_trusts_a_proxy_on_a_unix_socket_only_when_told(peer: str) -> None:
    params = server(REMOTE_ADDR=peer, HTTP_X_FORWARDED_FOR="10.0.0.1, 198.51.100.7")

    assert VisitorFactory(trust_unix_socket=True).from_server_params(params).ip == "198.51.100.7"
    assert (
        VisitorFactory(["10.0.0.0/8"], trust_unix_socket=True)
        .from_server_params(server(REMOTE_ADDR=peer, HTTP_X_FORWARDED_FOR="198.51.100.7, 10.0.0.1"))
        .ip
        == "198.51.100.7"
    )

    with pytest.raises(ValueError, match="is not a valid IP address"):
        VisitorFactory().from_server_params(params)

    with pytest.raises(ValueError, match="is not a valid IP address"):
        VisitorFactory(trust_unix_socket=True).from_server_params(server(REMOTE_ADDR=peer))


def test_trusts_no_address_as_a_unix_socket() -> None:
    params = server(REMOTE_ADDR="10.0.0.1", HTTP_X_FORWARDED_FOR="198.51.100.7")

    assert VisitorFactory(trust_unix_socket=True).from_server_params(params).ip == "10.0.0.1"


def test_walks_a_proxy_chain_right_to_left_and_ignores_what_the_client_prepended() -> None:
    # The client sent "X-Forwarded-For: 1.1.1.1"; the CDN and the load balancer appended.
    visitor = VisitorFactory(["10.0.0.0/8", "192.0.2.0/24"]).from_server_params(
        server(REMOTE_ADDR="10.0.0.1", HTTP_X_FORWARDED_FOR="1.1.1.1, 198.51.100.7, 192.0.2.50")
    )

    assert visitor.ip == "198.51.100.7"


def test_stops_at_the_last_trusted_hop_when_an_entry_is_malformed() -> None:
    visitor = VisitorFactory(["10.0.0.0/8", "192.0.2.0/24"]).from_server_params(
        server(REMOTE_ADDR="10.0.0.1", HTTP_X_FORWARDED_FOR="1.1.1.1, <script>, 192.0.2.50")
    )

    assert visitor.ip == "192.0.2.50"


def test_uses_the_left_most_hop_when_every_hop_is_trusted() -> None:
    visitor = VisitorFactory(["10.0.0.0/8"]).from_server_params(
        server(REMOTE_ADDR="10.0.0.1", HTTP_X_FORWARDED_FOR="10.1.1.1, 10.2.2.2")
    )

    assert visitor.ip == "10.1.1.1"


def test_treats_an_empty_forwarding_header_as_absent() -> None:
    visitor = VisitorFactory(["10.0.0.0/8"]).from_server_params(
        server(REMOTE_ADDR="10.0.0.1", HTTP_X_FORWARDED_FOR="")
    )

    assert visitor.ip == "10.0.0.1"


def test_strips_ports_and_brackets_and_handles_ipv6_proxies() -> None:
    factory = VisitorFactory(["2001:db8:ffff::/48"])

    visitor = factory.from_server_params(
        server(
            REMOTE_ADDR="2001:db8:ffff::1",
            HTTP_X_FORWARDED_FOR="[2001:db8::7]:4711, 198.51.100.7:8080",
        )
    )
    assert visitor.ip == "198.51.100.7"

    visitor = factory.from_server_params(
        server(REMOTE_ADDR="2001:db8:ffff::1", HTTP_X_FORWARDED_FOR="[2001:db8::7]:4711")
    )
    assert visitor.ip == "2001:db8::7"


def test_reads_rfc_7239_forwarded_headers() -> None:
    visitor = VisitorFactory(["10.0.0.0/8"], "Forwarded").from_server_params(
        server(
            REMOTE_ADDR="10.0.0.1",
            HTTP_FORWARDED=(
                'for=1.1.1.1, For="[2001:db8:cafe::17]:4711";proto=https, for=10.0.0.2;by=10.0.0.1'
            ),
            HTTP_X_FORWARDED_FOR="9.9.9.9",
        )
    )

    assert visitor.ip == "2001:db8:cafe::17"


def test_treats_a_forwarded_element_without_for_as_malformed() -> None:
    visitor = VisitorFactory(["10.0.0.0/8"], "Forwarded").from_server_params(
        server(REMOTE_ADDR="10.0.0.1", HTTP_FORWARDED="for=1.1.1.1, proto=https")
    )

    assert visitor.ip == "10.0.0.1"


def test_reads_single_address_headers_such_as_cf_connecting_ip() -> None:
    visitor = VisitorFactory(["173.245.48.0/20"], "CF-Connecting-IP").from_server_params(
        server(REMOTE_ADDR="173.245.48.5", HTTP_CF_CONNECTING_IP="2001:db8::99")
    )

    assert visitor.ip == "2001:db8::99"


@pytest.mark.parametrize(
    ("proxies", "header"),
    [
        pytest.param(["10.0.0.0/33"], "X-Forwarded-For", id="bad proxy"),
        pytest.param([], "X-Forwarded-For\r\n", id="bad header"),
        pytest.param([], "X-Forwarded-For\n", id="header with a trailing newline"),
    ],
)
def test_rejects_invalid_configuration(proxies: list[str], header: str) -> None:
    with pytest.raises(ValueError):  # noqa: PT011 -- each case has its own message
        VisitorFactory(proxies, header)


def asgi_scope(**extra: object) -> dict[str, object]:
    return {
        "type": "http",
        "method": "delete",
        "path": "/api/items/7",
        "raw_path": b"/api/items/7",
        "query_string": b"x=1",
        "headers": [
            (b"user-agent", b"curl/8"),
            (b"x-forwarded-for", b"1.1.1.1"),
            (b"X-Forwarded-For", b"198.51.100.7"),
            (b"cookie", b"ssjd=1"),
        ],
        "client": ("10.0.0.1", 52000),
        **extra,
    }


def test_builds_a_visitor_from_an_asgi_scope() -> None:
    visitor = VisitorFactory(["10.0.0.0/8"]).from_asgi_scope(asgi_scope(), "sess-2")

    assert visitor.ip == "198.51.100.7"
    assert visitor.method == "DELETE"
    assert visitor.path == "/api/items/7"
    assert visitor.user_agent == "curl/8"
    assert visitor.cookie("ssjd") == "1"
    assert visitor.session_id == "sess-2"
    assert visitor.header("x-forwarded-for") == "1.1.1.1, 198.51.100.7"


def test_joins_the_cookie_headers_of_an_http2_asgi_scope_as_one_cookie_list() -> None:
    # HTTP/2 sends each cookie in a header field of its own (RFC 9113, 8.2.3).
    scope = asgi_scope(
        headers=[(b"cookie", b"a=1"), (b"Cookie", b"ssjd=1"), (b"accept", b"a"), (b"accept", b"b")]
    )
    visitor = VisitorFactory().from_asgi_scope(scope)

    assert visitor.header("cookie") == "a=1; ssjd=1"
    assert visitor.cookie("ssjd") == "1"
    assert visitor.cookie("a") == "1"
    assert visitor.header("accept") == "a, b"


def test_rejects_positional_options_on_a_plain_request() -> None:
    with pytest.raises(TypeError):
        VisitorFactory().from_request("192.0.2.1", "POST")  # type: ignore[call-arg]


def test_ignores_spoofed_headers_on_an_asgi_scope_from_an_untrusted_client() -> None:
    scope = asgi_scope(client=["203.0.113.10", 52000], headers=[(b"x-forwarded-for", b"1.1.1.1")])

    assert VisitorFactory(["10.0.0.0/8"]).from_asgi_scope(scope).ip == "203.0.113.10"


def test_reads_what_an_asgi_server_may_leave_out() -> None:
    factory = VisitorFactory()

    # No raw_path: the decoded path is encoded back.
    assert factory.from_asgi_scope(asgi_scope(raw_path=None, path="/my page")).path == "/my%20page"
    # Neither, no method, odd headers.
    visitor = factory.from_asgi_scope(
        {"client": ("192.0.2.1", 1), "headers": [(b"a", "not bytes"), (b"b",), b"c"]}
    )
    assert (visitor.path, visitor.method, dict(visitor.headers)) == ("/", "GET", {})
    assert factory.from_asgi_scope({"client": ("192.0.2.1", 1), "headers": 7}).headers == {}

    for client in (None, (), [7, 1]):
        with pytest.raises(ValueError, match="is not a valid IP address"):
            factory.from_asgi_scope(asgi_scope(client=client))


# -- non-ASCII paths: sent raw or percent-encoded, one path, as in PHP's bytes --

_ENCODED_KANJI = "/%E7%AE%A1%E7%90%86/x"


@pytest.mark.parametrize(
    "build",
    [
        pytest.param(
            lambda f: f.from_asgi_scope(asgi_scope(raw_path="/管理/x".encode())), id="asgi raw"
        ),
        pytest.param(
            lambda f: f.from_asgi_scope(asgi_scope(raw_path=_ENCODED_KANJI.encode())),
            id="asgi raw encoded",
        ),
        pytest.param(
            lambda f: f.from_asgi_scope(asgi_scope(raw_path=None, path="/管理/x")), id="asgi path"
        ),
        pytest.param(
            lambda f: f.from_wsgi_environ(
                {"REMOTE_ADDR": "192.0.2.1", "REQUEST_URI": "/管理/x".encode().decode("latin-1")}
            ),
            id="wsgi request uri",
        ),
        pytest.param(
            lambda f: f.from_wsgi_environ(
                {"REMOTE_ADDR": "192.0.2.1", "RAW_URI": "/管理/x".encode().decode("latin-1")}
            ),
            id="wsgi raw uri",
        ),
        pytest.param(
            lambda f: f.from_wsgi_environ({"REMOTE_ADDR": "192.0.2.1", "REQUEST_URI": "/管理/x"}),
            id="wsgi uri that is not a native string",
        ),
        pytest.param(
            lambda f: f.from_wsgi_environ({"REMOTE_ADDR": "192.0.2.1", "RAW_URI": _ENCODED_KANJI}),
            id="wsgi encoded",
        ),
        pytest.param(
            lambda f: f.from_wsgi_environ(
                {"REMOTE_ADDR": "192.0.2.1", "PATH_INFO": "/管理/x".encode().decode("latin-1")}
            ),
            id="wsgi path info",
        ),
        pytest.param(
            lambda f: f.from_wsgi_environ({"REMOTE_ADDR": "192.0.2.1", "PATH_INFO": "/管理/x"}),
            id="wsgi path info that is not a native string",
        ),
        pytest.param(
            lambda f: f.from_server_params({"REMOTE_ADDR": "192.0.2.1", "REQUEST_URI": "/管理/x"}),
            id="server params",
        ),
        pytest.param(
            lambda f: f.from_server_params(
                {"REMOTE_ADDR": "192.0.2.1", "REQUEST_URI": _ENCODED_KANJI}
            ),
            id="server params encoded",
        ),
    ],
)
def test_reads_a_non_ascii_path_alike_whether_sent_raw_or_percent_encoded(
    build: Callable[[VisitorFactory], Visitor],
) -> None:
    visitor = build(VisitorFactory())

    assert visitor.path == _ENCODED_KANJI
    assert visitor.router_path == "/管理/x"
    assert visitor.normalized_path == "/管理/x"


def test_keeps_the_ascii_of_a_raw_path_as_sent_and_its_invalid_utf8_as_bytes() -> None:
    factory = VisitorFactory()

    visitor = factory.from_asgi_scope(asgi_scope(raw_path=b"/a b/%2F/\xff"))

    assert visitor.path == "/a b/%2F/%FF"
    assert visitor.path == factory.from_asgi_scope(asgi_scope(raw_path=b"/a b/%2F/%FF")).path


@pytest.mark.parametrize(
    ("target", "path"),
    [
        # As PHP 8.4's parse_url($target, PHP_URL_PATH) reads them.
        ("http://example.com/a/b", "/a/b"),
        ("example.com:80/x", "/x"),
        ("x:80", "/"),
        ("x:0/y", "/y"),
        (":80/x", "/"),
        (":", "/"),
        ("http:///x", "/"),
        ("http://u@h:99999/x", "/"),
        ("http://h:8a/x", "/x"),
        ("http://h:x/x", "/"),
        ("http://h:123456/x", "/"),
        ("http://h:/x", "/x"),
        ("http://u:p@[::1]/x", "/x"),
        ("http://[::1]:80/x", "/x"),
        ("http://h", "/"),
        ("http:", "/"),
        ("h/x:1", "/x:1"),
        ("h/x:99999", "/"),
        ("h/x:1234567", "/h/x:1234567"),
        ("h/x:", "/h/x:"),
        ("h/x:a", "/h/x:a"),
        ("a:b/c", "/b/c"),
        ("mailto:x/y", "/x/y"),
        ("a.com:123456/x", "/123456/x"),
        ("http:/x", "/x"),
        ("file:///etc/x", "/etc/x"),
        ("file:///c:/x", "/c:/x"),
        ("relative", "/relative"),
        ("a\x01b", "/a_b"),  # control characters become "_"
        ("http://h/\x7f\t", "/__"),
    ],
)
def test_reads_the_path_of_an_absolute_form_target_as_php_parse_url_does(
    target: str, path: str
) -> None:
    visitor = VisitorFactory().from_server_params(
        {"REMOTE_ADDR": "192.0.2.1", "REQUEST_URI": target}
    )

    assert visitor.path == path


@pytest.mark.parametrize(
    ("url", "path"),
    [
        # Targets that start with "/" never reach parse_url(), but it reads these so.
        ("//h/x:a", "/x:a"),
        ("//h:1/x:a", "/x:a"),
        ("//h", None),
        ("//h:x/y", None),
        ("/x:1", None),
    ],
)
def test_follows_parse_url_for_scheme_relative_urls(url: str, path: str | None) -> None:
    assert _url_path(url) == path


def test_builds_a_visitor_from_a_plain_request() -> None:
    visitor = VisitorFactory().from_request(
        "192.0.2.1",
        method="post",
        target="/café?x=1",
        headers=[("User-Agent", "Mozilla/5.0"), ("Accept", "text/html"), ("accept", "*/*")],
        session_id="abc",
    )

    assert visitor.ip == "192.0.2.1"
    assert visitor.method == "POST"
    assert visitor.path == "/caf%C3%A9"
    assert visitor.user_agent == "Mozilla/5.0"
    assert visitor.headers["accept"] == "text/html, */*"
    assert visitor.session_id == "abc"
    assert visitor.path == VisitorFactory().from_request("192.0.2.1", target="/caf%C3%A9").path


def test_reads_a_plain_request_as_the_server_params_of_the_same_request() -> None:
    plain = VisitorFactory(["10.0.0.0/8"]).from_request(
        "10.0.0.1",
        method="GET",
        target="http://example.com/a/b",
        headers={"X-Forwarded-For": "203.0.113.9"},
    )
    params = VisitorFactory(["10.0.0.0/8"]).from_server_params(
        {
            "REMOTE_ADDR": "10.0.0.1",
            "REQUEST_METHOD": "GET",
            "REQUEST_URI": "http://example.com/a/b",
            "HTTP_X_FORWARDED_FOR": "203.0.113.9",
        }
    )

    assert plain == params
    assert plain.ip == "203.0.113.9"
    assert plain.path == "/a/b"


def test_adds_the_cookies_of_a_plain_request_to_its_cookie_header() -> None:
    factory = VisitorFactory()
    both = factory.from_request(
        "192.0.2.1", headers=[("Cookie", "a=1"), ("Cookie", "b=2")], cookies={"ssjd": "1"}
    )
    alone = factory.from_request("192.0.2.1", cookies={"ssjd": "1", "x": ""})

    assert both.headers["cookie"] == "a=1; b=2; ssjd=1"
    assert alone.headers["cookie"] == "ssjd=1; x="
    assert "cookie" not in factory.from_request("192.0.2.1", cookies={}).headers


@pytest.mark.parametrize(
    ("name", "value"), [("a b", "1"), ("a=b", "1"), ("", "1"), ("a", "1;b=2"), ("a", "1\n")]
)
def test_refuses_a_cookie_that_cannot_be_sent_in_a_header(name: str, value: str) -> None:
    with pytest.raises(ValueError, match="cannot be sent in a Cookie header"):
        VisitorFactory().from_request("192.0.2.1", cookies={name: value})


def test_fails_when_a_plain_request_has_no_usable_client_address() -> None:
    with pytest.raises(ValueError, match="not a valid IP"):
        VisitorFactory().from_request("")
