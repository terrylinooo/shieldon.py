"""PanelRequest and PanelResponse: what the panel reads and answers."""

import pytest

from shieldon.panel.request import PanelRequest
from shieldon.panel.response import PanelResponse


def request(**headers: str) -> PanelRequest:
    return PanelRequest(
        "GET", "/shieldon", headers={k.replace("_", "-"): v for k, v in headers.items()}
    )


def test_reads_headers_by_any_case() -> None:
    assert request(accept="text/html").header("Accept") == "text/html"
    assert request().header("accept") is None


def test_reads_the_first_cookie_of_a_name() -> None:
    cookies = request(cookie='a=1; shieldon_session="abc" ; shieldon_session=def; broken; =x')

    assert cookies.cookie("shieldon_session") == "abc"
    assert cookies.cookie("a") == "1"
    assert cookies.cookie("broken") is None
    assert request().cookie("a") is None


@pytest.mark.parametrize(
    ("headers", "expected"),
    [
        ({}, False),
        ({"accept": "text/html,application/xhtml+xml"}, False),
        ({"accept": "application/json"}, True),
        ({"accept": "application/problem+json"}, True),
        ({"accept": "text/html;q=0.5, application/json"}, True),
        ({"accept": "application/json;q=0.1, text/html"}, False),
        ({"accept": "application/json;q=oops, text/html"}, False),
        ({"accept": "  , application/json"}, True),
        ({"x_requested_with": "XMLHttpRequest"}, True),
        ({"x_requested_with": "XMLHttpRequest", "accept": "*/*"}, True),
        ({"x_requested_with": "XMLHttpRequest", "accept": "text/html"}, False),
        ({"x_requested_with": "XMLHttpRequest", "x_pjax": "true"}, False),
    ],
)
def test_expects_json_as_laravel_does(headers: dict[str, str], expected: bool) -> None:
    assert request(**headers).expects_json() is expected


def test_builds_json_html_and_redirects() -> None:
    json = PanelResponse.json(401, {"message": "Ünauthenticated."})

    assert json.header("content-type") == "application/json"
    assert json.body == '{"message":"Ünauthenticated."}'.encode()
    assert PanelResponse.html(200, "<p>").header("Content-Type") == "text/html; charset=utf-8"
    assert PanelResponse.redirect("/shieldon/login").headers == (("Location", "/shieldon/login"),)
    assert PanelResponse(204).header("location") is None
    assert PanelResponse(204).with_headers(("A", "1"), ("B", "2")).headers == (
        ("A", "1"),
        ("B", "2"),
    )
