"""Psr18FormPosterTest.php: the FormPoster on an HttpClient."""

import pytest
from tests.fakes.fake_http_client import FakeHttpClient

from shieldon.captcha._encoding import form_encode
from shieldon.captcha.urllib_form_poster import UrllibFormPoster
from shieldon.http_client.errors import NetworkError, RequestError
from shieldon.http_client.message import HttpRequest, HttpResponse


def test_posts_the_fields_form_encoded_and_decodes_the_json_answer() -> None:
    client = FakeHttpClient(HttpResponse(200, (), b'{"success":true,"score":0.9}'))

    answer = UrllibFormPoster(client).post(
        "https://example.com/verify", {"secret": "s&t", "response": "a b"}
    )

    assert answer == {"success": True, "score": 0.9}
    request = client.requests[0]
    assert request.method == "POST"
    assert request.url == "https://example.com/verify"
    assert request.header("Content-Type") == "application/x-www-form-urlencoded"
    assert request.header("accept") == "application/json"
    assert request.body == b"secret=s%26t&response=a+b"


@pytest.mark.parametrize(
    "answer",
    [
        pytest.param(HttpResponse(500, (), b'{"success":true}'), id="server error"),
        pytest.param(HttpResponse(302, (), b'{"success":true}'), id="redirect"),
        pytest.param(HttpResponse(199, (), b'{"success":true}'), id="informational"),
        pytest.param(HttpResponse(200, (), b"<html>"), id="not JSON"),
        pytest.param(HttpResponse(200, (), b"true"), id="JSON scalar"),
        pytest.param(HttpResponse(200, (), b"[1, 2]"), id="JSON list"),
        pytest.param(HttpResponse(200, (), b'{"score": NaN}'), id="NaN, which PHP refuses"),
        pytest.param(HttpResponse(200, (), b'{"a": "\xff"}'), id="not UTF-8"),
        pytest.param(HttpResponse(200, (), b"[" * 100_000), id="nested too deep"),
        pytest.param(
            HttpResponse(200, (), b'{"a":' + b"[" * 511 + b"]" * 511 + b"}"),
            id="nested 512 deep, past json_decode()'s default depth",
        ),
        pytest.param(NetworkError("timed out"), id="network error"),
        pytest.param(RequestError("refused"), id="request error"),
    ],
)
def test_returns_none_for_errors_other_statuses_and_bodies_that_are_not_json_objects(
    answer: HttpResponse | Exception,
) -> None:
    assert UrllibFormPoster(FakeHttpClient(answer)).post("https://example.com/verify", {}) is None


def test_encodes_fields_as_http_build_query_with_rfc_1738() -> None:
    assert form_encode({"a b": "~é/+", "x": ""}) == "a+b=%7E%C3%A9%2F%2B&x="
    assert form_encode({"lone": "\udcff"}) == "lone=%FF"


def test_lets_errors_other_than_the_client_s_through() -> None:
    with pytest.raises(ZeroDivisionError):
        UrllibFormPoster(FakeHttpClient(ZeroDivisionError())).post("https://example.com", {})


def test_reads_the_json_body_of_the_last_request() -> None:
    client = FakeHttpClient()
    client.send(HttpRequest("POST", "https://example.com", (), b'{"a": 1}'))

    assert client.last_json() == {"a": 1}

    client.send(HttpRequest("GET", "https://example.com"))

    assert client.last_json() == {}


def test_decodes_an_answer_nested_to_json_decode_s_default_depth() -> None:
    body = b'{"a":' + b"[" * 510 + b"]" * 510 + b"}"

    answer = UrllibFormPoster(FakeHttpClient(HttpResponse(200, (), body))).post(
        "https://x.test", {}
    )

    assert answer is not None
