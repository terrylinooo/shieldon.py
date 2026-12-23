"""Replays the contract's cases (contracts/panel/cases) against a Panel.

As the contract README's "Replaying the cases" says: a fresh panel on the
seed per case, the clock at the seed's ``now``, CSRF checks on; the actor
signs in through the API itself (``GET /api/auth/session``, ``POST
/api/auth/login`` and, for a second factor, ``POST /api/auth/two-factor``
with the TOTP code at the clock's time); then each step, with its
``advance``, ``repeat``, ``capture`` and request placeholders, compared by
the header and body rules, and every answer checked against
``openapi.json`` (a documented status, a body that fits its schema).
"""

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

from tests.fakes import json_schema
from tests.fakes.panels import CONTRACT, SEED, make_panel

from shieldon.auth.totp import Totp
from shieldon.clock.frozen_clock import FrozenClock
from shieldon.clock.timestamp import Timestamp
from shieldon.panel.panel import Panel
from shieldon.panel.request import PanelRequest
from shieldon.panel.response import PanelResponse

OPENAPI: Final[dict[str, Any]] = json.loads((CONTRACT / "openapi.json").read_text(encoding="utf-8"))
# The operations served so far: stage P1a's pages and logo, P1b's sign-in and
# account, P2a's and P2b's read-only pages.
SERVED: Final = frozenset(
    {
        "getLoginPage",
        "getShellHome",
        "getShellPage",
        "getLogo",
        "getSession",
        "login",
        "verifyTwoFactor",
        "logout",
        "confirmPassword",
        "getAccount",
        "beginTwoFactor",
        "confirmTwoFactor",
        "disableTwoFactor",
        "changePassword",
        "regenerateRecoveryCodes",
        "getDashboard",
        "getEdge",
        "listRules",
        "getRule",
        "listLogs",
        "listAudit",
        "listUsers",
        "getSettings",
        "getSystem",
        "runNetworkChecks",
        "testEdgeProvider",
        "getEdgeBlocklist",
        "listEdgeRanges",
        "getEdgeRanges",
        "checkEdgeRange",
        "getPipeline",
        "checkPipeline",
        "trialPipeline",
        "getProbes",
        "testProbe",
    }
)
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
_REQUEST_PLACEHOLDER: Final = re.compile(r"<(capture|totp):([A-Za-z0-9_]+)>")
# The built-in stages' descriptions that name the PHP package's commands and
# Blade component (PORTING.md, "Stage descriptions naming Laravel"): the
# cases record PHP's words, this port answers its own (PANEL.md, "Pending
# upstream"). Each is held to the PHP words it replaces, so that a change
# upstream fails here rather than passing unseen: by stage id, PHP's part
# and this port's.
PORT_DESCRIPTIONS: Final = {
    "rule_list": ("with the API or shieldon:ban,", "with the API or the ban command,"),
    "honeypot": (" (made by shieldon:honeypot generate)", ""),
    "cookie": (
        "Needs <x-shieldon::cookie-script /> in your layout",
        "Needs the cookie script in your layout",
    ),
}


def cases() -> list[Path]:
    return sorted((CONTRACT / "cases").glob("*.json"))


def load(path: Path) -> dict[str, Any]:
    return dict(json.loads(path.read_text(encoding="utf-8")))


def served(case: dict[str, Any]) -> bool:
    """Whether every step of ``case`` calls an operation served so far."""
    return all(step["operationId"] in SERVED for step in case["steps"])


def served_steps(case: dict[str, Any]) -> int:
    """How many of the case's first steps call an operation served so far."""
    count = 0

    for step in case["steps"]:
        if step["operationId"] not in SERVED:
            break
        count += 1

    return count


@dataclass
class Client:
    """The test client of one case: the session's cookie and its latest CSRF token."""

    panel: Panel
    clock: FrozenClock
    cookie: str | None = None
    csrf: str | None = None
    captured: dict[str, Any] = field(default_factory=dict)

    def send(self, spec: dict[str, Any]) -> PanelResponse:
        response = self.panel.handle(self.request(spec))
        self.cookie = _cookie(response) or self.cookie
        self.csrf = _csrf(response) or self.csrf

        return response

    def request(self, spec: dict[str, Any]) -> PanelRequest:
        """The request a step sends, with the defaults the README lists."""
        path = spec["path"]
        api = path.startswith("/api/")
        headers = {
            "host": "localhost",
            "user-agent": SEED["client"]["user_agent"],
            "accept": "application/json" if api else "text/html,application/xhtml+xml",
        }

        if api:
            headers["x-requested-with"] = "XMLHttpRequest"

        if spec["method"] != "GET" and spec.get("csrf", True) and self.csrf is not None:
            headers["x-csrf-token"] = self.csrf

        body = b""

        if "body" in spec:
            headers["content-type"] = "application/json"
            body = json.dumps(self.filled(spec["body"])).encode("utf-8")

        headers.update({name.lower(): value for name, value in spec.get("headers", {}).items()})

        if self.cookie is not None:
            headers["cookie"] = f"shieldon_session={self.cookie}"

        return PanelRequest(
            method=spec["method"],
            path="/shieldon" + ("" if path == "/" else path),
            query=spec.get("query", {}),
            headers=headers,
            body=body,
            client_ip=SEED["client"]["ip"],
        )

    def filled(self, value: Any) -> Any:
        """``value`` with its request placeholders: ``<capture:name>``, ``<totp:name>``."""
        if isinstance(value, dict):
            return {key: self.filled(item) for key, item in value.items()}

        if isinstance(value, list):
            return [self.filled(item) for item in value]

        if isinstance(value, str) and (found := _REQUEST_PLACEHOLDER.fullmatch(value)):
            captured = self.captured[found[2]]

            return captured if found[1] == "capture" else self.totp(str(captured))

        return value

    def totp(self, secret: str) -> str:
        return Totp.code(secret, Timestamp.of(self.clock.now()))

    def sign_in(self, username: str) -> None:
        """Sign in as a person would: the session, the password, the code at the clock's time."""
        user = next(user for user in SEED["users"] if user["username"] == username)
        self.send({"method": "GET", "path": "/api/auth/session"})
        answer = self.send(
            {
                "method": "POST",
                "path": "/api/auth/login",
                "body": {"username": username, "password": user["password"]},
            }
        )
        state = json.loads(answer.body)["state"]

        if state == "two_factor":
            code = self.totp(user["two_factor"]["secret"])
            answer = self.send(
                {"method": "POST", "path": "/api/auth/two-factor", "body": {"code": code}}
            )
            state = json.loads(answer.body)["state"]

        assert state in {"signed_in", "two_factor_setup"}, f"signing in as {username}: {state}"


def start(case: dict[str, Any]) -> Client:
    """A fresh panel on the seed, the case's actor signed in (``sudo`` false: 20 minutes ago)."""
    panel, clock = make_panel()
    client = Client(panel, clock)
    actor = case["actor"]

    if actor["user"] is None:
        client.send({"method": "GET", "path": "/api/auth/session"})

        return client

    sudo = actor.get("sudo", True)

    if not sudo:
        clock.advance(-20 * 60)

    client.sign_in(actor["user"])

    if not sudo:
        clock.advance(20 * 60)

    return client


def replay(case: dict[str, Any], steps: int | None = None) -> Client:
    """Run ``case``'s steps (its first ``steps``) on a fresh panel; AssertionError on a miss."""
    client = start(case)

    for step in case["steps"][:steps]:
        client.clock.advance(step.get("advance", 0))

        for _ in range(step.get("repeat", 1)):
            response = client.send(step["request"])
            check(step["operationId"], response, step["expected"])

        answer = json.loads(response.body) if response.body.startswith(b"{") else None

        for name, path in step.get("capture", {}).items():
            client.captured[name] = _dig(answer, path)

    return client


def check(operation: str, response: PanelResponse, expected: dict[str, Any]) -> None:
    assert response.status == expected["status"], (operation, response.status, response.body)
    documented(operation, response)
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
        assert actual == expected["headers"].get(name), f"{operation}: {name}: {actual}"

    if "html" in expected:
        match = _BOOTSTRAP.search(response.body.decode("utf-8"))
        assert match is not None, operation
        assert matches(json.loads(match[1]), expected["html"]["bootstrap"]), operation

    if "body" in expected:
        actual_body = json.loads(response.body)
        wanted = port_words(expected["body"]) if "stages" in expected["body"] else expected["body"]
        assert matches(actual_body, wanted), (operation, actual_body)

    if expected.get("empty"):
        assert response.body == b"", operation


def port_words(body: dict[str, Any]) -> dict[str, Any]:
    """``getPipeline``'s recorded body with this port's words in ``PORT_DESCRIPTIONS``."""
    stages = []

    for stage in body["stages"]:
        if stage["id"] in PORT_DESCRIPTIONS:
            php, port = PORT_DESCRIPTIONS[stage["id"]]
            assert php in stage["description"], f"{stage['id']}: the PHP words changed"
            stages.append({**stage, "description": stage["description"].replace(php, port)})
        else:
            stages.append(stage)

    return {**body, "stages": stages}


def documented(operation: str, response: PanelResponse) -> None:
    """The answer's status is one ``openapi.json`` gives the operation, its body fits the schema."""
    spec = next(
        item[method]
        for item in OPENAPI["paths"].values()
        for method in item
        if isinstance(item[method], dict) and item[method].get("operationId") == operation
    )
    answer = spec["responses"].get(str(response.status))
    assert answer is not None, f"{operation}: {response.status} is not documented"

    if "$ref" in answer:
        answer = json_schema.resolve(OPENAPI, answer["$ref"])

    content = answer.get("content", {})
    media = _media(response.header("content-type") or "")

    if not content:
        # A redirect, no body, or an HTML error page (which the README leaves uncompared).
        assert response.status == 302 or media in {"", "text/html"}, f"{operation}: {media}"
        return

    assert media in content, f"{operation}: {media} is not among {list(content)}"

    if media == "application/json":
        value = json.loads(response.body)
        schema = content[media]["schema"]
    elif media == "text/html":
        match = _BOOTSTRAP.search(response.body.decode("utf-8"))
        assert match is not None, operation
        value = json.loads(match[1])
        schema = {"$ref": "#/components/schemas/ShellBootstrap"}
    else:
        return

    problems = json_schema.errors(OPENAPI, schema, value)
    assert problems == [], f"{operation}: {problems}"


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


def _dig(value: Any, path: str) -> Any:
    for part in path.split("."):
        value = value[int(part)] if isinstance(value, list) else value[part]

    return value


def _media(value: str) -> str:
    return value.split(";", maxsplit=1)[0].strip().lower()


def _normalised(name: str, values: list[str]) -> str:
    if name == "content-type":
        return _media(values[0])

    if name in {"cache-control", "content-security-policy"}:
        # A set: of directives, or of policies (a browser enforces each header's).
        parts = (part.strip() for value in values for part in value.split(","))
        return ", ".join(
            sorted(part.lower() if name == "cache-control" else part for part in parts)
        )

    return values[0]


def _csrf(response: PanelResponse) -> str | None:
    """The CSRF token an answer gives: the session's, the password change's or the shell's."""
    media = _media(response.header("content-type") or "")
    token: object = None

    if media == "application/json" and response.body.startswith(b"{"):
        token = json.loads(response.body).get("csrf_token")
    elif media == "text/html" and (match := _BOOTSTRAP.search(response.body.decode("utf-8"))):
        token = json.loads(match[1]).get("csrfToken")

    return token if isinstance(token, str) else None


def _cookie(response: PanelResponse) -> str | None:
    cookie = response.header("set-cookie")

    return None if cookie is None else cookie.split(";")[0].partition("=")[2]
