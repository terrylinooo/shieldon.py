"""The API's input, checked as Laravel's validator checks it."""

import pytest

from shieldon.panel.api import answers
from shieldon.panel.api.validation import Invalid, body, validate
from shieldon.panel.request import PanelRequest


def request(content_type: str, data: bytes) -> PanelRequest:
    return PanelRequest("POST", "/shieldon/api/auth/login", headers={"content-type": content_type},
                        body=data)  # fmt: skip


def test_reads_a_json_object_and_nothing_else() -> None:
    assert body(request("application/json; charset=utf-8", b'{"a": 1}')) == {"a": 1}
    assert body(request("application/vnd.api+json", b'{"a": 1}')) == {"a": 1}
    assert body(request("application/x-www-form-urlencoded", b"a=1")) == {}
    assert body(request("application/json", b"[1]")) == {}
    assert body(request("application/json", b"{not json")) == {}
    assert body(PanelRequest("POST", "/")) == {}


def test_gives_the_fields_present_and_refuses_each_broken_one_with_its_first_message() -> None:
    rules = {
        "username": ("required", "string", "max:5"),
        "password": ("required", "string", "confirmed"),
        "code": ("string",),
    }

    assert validate({"username": "ada", "password": "x", "password_confirmation": "x"}, rules) == {
        "username": "ada",
        "password": "x",
    }

    with pytest.raises(Invalid) as raised:
        validate({"username": "adalovelace", "password": 7, "code": "  "}, rules)

    assert raised.value.errors == {
        "username": ["The username field must not be greater than 5 characters."],
        "password": ["The password field must be a string."],
    }

    with pytest.raises(Invalid) as raised:
        validate({"username": " ", "password": "x", "password_confirmation": "y"}, rules)

    assert raised.value.errors == {
        "username": ["The username field is required."],
        "password": ["The password field confirmation does not match."],
    }


def test_requires_one_of_two() -> None:
    rules = {
        "current_password": ("required_without:code",),
        "code": ("required_without:current_password",),
    }

    assert validate({"code": "123456"}, rules) == {"code": "123456"}

    with pytest.raises(Invalid) as raised:
        validate({}, rules)

    assert raised.value.errors["current_password"] == [
        "The current password field is required when code is not present."
    ]


def test_refuses_a_rule_it_does_not_know() -> None:
    with pytest.raises(ValueError, match='"between:1,2" is not a rule'):
        validate({"a": "x"}, {"a": ("between:1,2",)})


def test_words_the_message_with_how_many_more_errors() -> None:
    one = answers.invalid({"a": ["A."]})
    two = answers.invalid({"a": ["A."], "b": ["B."]})
    three = answers.invalid({"a": ["A."], "b": ["B."], "c": ["C."]})

    assert one.status == 422
    assert b'"message":"A."' in one.body
    assert b'"message":"A. (and 1 more error)"' in two.body
    assert b'"message":"A. (and 2 more errors)"' in three.body
    assert str(Invalid.one("a", "A.")) == "A."


def test_takes_a_document_nested_as_deep_as_php_does_and_no_deeper() -> None:
    deepest = b'{"a":' + b"[" * 511 + b"]" * 511 + b"}"
    deeper = b'{"a":' + b"[" * 512 + b"]" * 512 + b"}"

    assert body(request("application/json", deepest)) != {}
    assert body(request("application/json", deeper)) == {}
    assert body(request("application/json", b'{"a":{"b":"\\ud83d\\ude00"}}')) == {
        "a": {"b": "\U0001f600"}
    }
    assert body(request("application/json", b'{"a":{"b":["\\ud83d"]}}')) == {}
