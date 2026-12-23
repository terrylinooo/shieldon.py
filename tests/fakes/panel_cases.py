"""Replays the contract's cases (contracts/panel/cases) against a Panel.

Stage P1a serves the pages and the logo; a case is replayed here when
every step calls one of those operations. The actor signs in as the
sign-in would leave the session (the sign-in API comes with stage P1b).
"""

import json
import re
from pathlib import Path
from typing import Any, Final

from tests.fakes.panels import CONTRACT, SEED, make_panel, signed_in

from shieldon.panel.request import PanelRequest
from shieldon.panel.response import PanelResponse

SERVED: Final = frozenset({"getLoginPage", "getShellHome", "getShellPage", "getLogo"})
COMPARED: Final = (
    "content-type",
    "location",
    "cache-control",
    "x-robots-tag",
    "x-content-type-options",
    "x-frame-options",
    "content-security-policy",
    "retry-after",
    "x-ratelimit-limit",
    "x-ratelimit-remaining",
)
_TYPES: Final[dict[str, type | tuple[type, ...]]] = {
    "string": str,
    "integer": int,
    "number": (int, float),
    "boolean": bool,
    "object": dict,
    "array": list,
    "null": type(None),
}
_BOOTSTRAP: Final = re.compile(
    r'<script type="application/json" id="shieldon-panel-config">(.*?)</script>', re.S
)


def cases() -> list[Path]:
    return sorted((CONTRACT / "cases").glob("*.json"))


def load(path: Path) -> dict[str, Any]:
    return dict(json.loads(path.read_text(encoding="utf-8")))


def served(case: dict[str, Any]) -> bool:
    return all(step["operationId"] in SERVED for step in case["steps"])


def replay(case: dict[str, Any]) -> None:
    """Run every step of ``case`` on a fresh panel; AssertionError at the first difference."""
    panel, clock = make_panel()
    actor = case["actor"]
    cookie = None

    if actor["user"] is not None:
        sudo = actor.get("sudo", True)

        if not sudo:
            clock.advance(-20 * 60)

        cookie = signed_in(panel, actor["user"])

        if not sudo:
            clock.advance(20 * 60)

    for step in case["steps"]:
        clock.advance(step.get("advance", 0))

        for _ in range(step.get("repeat", 1)):
            response = panel.handle(request(step["request"], cookie))
            check(step["operationId"], response, step["expected"])
            cookie = _cookie(response) or cookie


def request(spec: dict[str, Any], cookie: str | None) -> PanelRequest:
    path = spec["path"]
    api = path.startswith("/api/")
    headers = {
        "user-agent": SEED["client"]["user_agent"],
        "accept": "application/json" if api else "text/html,application/xhtml+xml",
    }

    if api:
        headers["x-requested-with"] = "XMLHttpRequest"

    headers.update({name.lower(): value for name, value in spec.get("headers", {}).items()})

    if cookie is not None:
        headers["cookie"] = f"shieldon_session={cookie}"

    return PanelRequest(
        method=spec["method"],
        path="/shieldon" + ("" if path == "/" else path),
        query=spec.get("query", {}),
        headers=headers,
        client_ip=SEED["client"]["ip"],
    )


def check(operation: str, response: PanelResponse, expected: dict[str, Any]) -> None:
    assert response.status == expected["status"], operation
    content_type = _media(response.header("content-type") or "")
    shell = response.status == 200 and content_type == "text/html"
    image = response.status == 200 and content_type.startswith("image/")

    for name in COMPARED:
        values = [value for key, value in response.headers if key.lower() == name]
        ignored = (
            (name == "content-type" and (not response.body or response.status == 302))
            or (name.startswith("x-ratelimit-") and response.status != 429)
            or (
                name in {"cache-control", "x-robots-tag", "x-content-type-options"}
                and not (shell or image)
            )
        )

        if ignored:
            continue

        actual = _normalised(name, values) if values else None
        assert actual == expected["headers"].get(name), f"{operation}: {name}"

    if "html" in expected:
        match = _BOOTSTRAP.search(response.body.decode("utf-8"))
        assert match is not None, operation
        assert matches(json.loads(match[1]), expected["html"]["bootstrap"]), operation

    if "body" in expected:
        assert matches(json.loads(response.body), expected["body"]), operation

    if expected.get("empty"):
        assert response.body == b"", operation


def matches(actual: object, expected: object) -> bool:
    """Whether ``actual`` is ``expected``, its placeholders standing for what may vary."""
    if isinstance(expected, str) and expected.startswith("<") and expected.endswith(">"):
        name = expected[1:-1]

        if name in {"any", "ecosystem"}:
            return True

        if name.startswith("any:"):
            kinds = [_TYPES[kind] for kind in name[4:].split("|")]
            return any(
                isinstance(actual, kind) and not (kind is int and isinstance(actual, bool))
                for kind in kinds
            )

    if isinstance(expected, dict):
        return (
            isinstance(actual, dict)
            and actual.keys() == expected.keys()
            and all(matches(actual[key], value) for key, value in expected.items())
        )

    if isinstance(expected, list):
        return (
            isinstance(actual, list)
            and len(actual) == len(expected)
            and all(matches(a, e) for a, e in zip(actual, expected, strict=True))
        )

    return type(actual) is type(expected) and actual == expected


def _media(value: str) -> str:
    return value.split(";", maxsplit=1)[0].strip().lower()


def _normalised(name: str, values: list[str]) -> str:
    if name == "content-type":
        return _media(values[0])

    if name == "cache-control":
        return ", ".join(
            sorted(part.strip().lower() for value in values for part in value.split(","))
        )

    if name == "content-security-policy":
        return ", ".join(sorted(value.strip() for value in values))

    return values[0]


def _cookie(response: PanelResponse) -> str | None:
    cookie = response.header("set-cookie")

    return None if cookie is None else cookie.split(";")[0].partition("=")[2]
