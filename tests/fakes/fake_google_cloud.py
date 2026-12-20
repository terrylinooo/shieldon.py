"""Google's OAuth token endpoint and the Network Security API that GoogleAddressGroups uses."""

import base64
import hashlib
import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Final, final
from urllib.parse import parse_qs, urlsplit

from tests.fakes.scripted_edge_http import SentRequest

from shieldon.edge.edge_response import EdgeResponse

EMAIL: Final = "shieldon@acme-prod.iam.gserviceaccount.com"
PROJECT: Final = "acme-prod"
TOKEN: Final = "ya29.c.b0Aaekm1-access-token"  # noqa: S105 - a test token

DATA: Final = Path(__file__).resolve().parent.parent / "data"
# A 2048-bit RSA key made for these tests by OpenSSL, and its modulus as
# OpenSSL printed it ("openssl rsa -noout -modulus"), so the signatures are
# checked against OpenSSL's view of the key, not the port's.
PRIVATE_KEY: Final = (DATA / "google_test_key.pem").read_text()
MODULUS: Final = int((DATA / "google_test_key.modulus").read_text(), 16)
EXPONENT: Final = 65537
_SHA256_PREFIX: Final = bytes.fromhex("3031300d060960864801650304020105000420")


def service_account_key(project: str | None = PROJECT) -> str:
    """The service account's JSON key, with the test private key."""
    key = {
        "type": "service_account",
        "project_id": project,
        "private_key_id": "abc123",
        "private_key": PRIVATE_KEY,
        "client_email": EMAIL,
        "client_id": "1234567890",
        "token_uri": "https://evil.example/token",
    }

    return json.dumps({name: value for name, value in key.items() if value})


def verifies(signing_input: bytes, signature: bytes) -> bool:
    """Whether ``signature`` is the RS256 signature of ``signing_input`` by the test key."""
    size = (MODULUS.bit_length() + 7) // 8

    if len(signature) != size:
        return False

    digest_info = _SHA256_PREFIX + hashlib.sha256(signing_input).digest()
    expected = b"\x00\x01" + b"\xff" * (size - len(digest_info) - 3) + b"\x00" + digest_info

    return pow(int.from_bytes(signature), EXPONENT, MODULUS).to_bytes(size) == expected


def _decode(part: str) -> bytes:
    return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))


@final
class FakeGoogleCloud:
    """Google's OAuth token endpoint for service accounts and the parts of the Network Security API.

    In memory, shaped as the documentation shows them
    (https://developers.google.com/identity/protocols/oauth2/service-account#httprest,
    https://docs.cloud.google.com/firewall/docs/reference/network-security/rest/v1/projects.locations.addressGroups).

    The token endpoint checks the JWT's signature with the account's public
    key and its claims. Items keep their order; each operation answers "not
    done" ``pending_polls`` times, then done, with ``fail_with`` as its
    error.
    """

    def __init__(self) -> None:
        # Keyed by group name.
        self.groups: dict[str, dict[str, object]] = {
            "shieldon-v4": {"type": "IPV4", "items": [], "capacity": 10_000},
            "shieldon-v6": {"type": "IPV6", "items": [], "capacity": 10_000},
        }
        self.requests: list[SentRequest] = []
        # The claims of every JWT exchanged.
        self.assertions: list[dict[str, object]] = []
        self.pending_polls = 1
        self.fail_with: str | None = None
        self.expires_in = 3599
        self._operations: dict[str, int] = {}

    def items(self, group: str) -> list[str]:
        items = self.groups[group]["items"]
        assert isinstance(items, list)
        return [str(item) for item in items]

    def calls(self) -> list[str]:
        """ "METHOD path" of every request but the sign-ins."""
        return [
            f"{r.method} {urlsplit(r.url).path[len('/v1/') :]}"
            for r in self.requests
            if r.url.startswith("https://networksecurity.googleapis.com/")
        ]

    def sign_ins(self) -> int:
        return len(self.assertions)

    def send(
        self,
        provider: str,
        method: str,
        url: str,
        headers: Mapping[str, str] | None = None,
        body: str = "",
    ) -> EdgeResponse:
        headers = dict(headers or {})
        self.requests.append(SentRequest(method, url, headers, body))

        if url == "https://oauth2.googleapis.com/token":
            return self._token(body)

        if headers.get("Authorization", "") != "Bearer " + TOKEN:
            return error(401, "UNAUTHENTICATED", "Request had invalid authentication credentials.")

        path = urlsplit(url).path[len("/v1/") :]
        prefix = f"projects/{PROJECT}/locations/global/"
        group = re.fullmatch(re.escape(prefix) + r"addressGroups/([^/:]+)(:\w+)?", path)

        if group is not None:
            return self._address_group(method, path, group[1], group[2] or "", body)

        if method == "GET" and re.fullmatch(re.escape(prefix) + "operations/.+", path):
            return self._operation(path)

        return error(404, "NOT_FOUND", "no such path")

    def _address_group(
        self, method: str, path: str, name: str, verb: str, body: str
    ) -> EdgeResponse:
        if name not in self.groups:
            return error(404, "NOT_FOUND", f"Resource '{path}' was not found")
        if (method, verb) == ("GET", ""):
            return self._group(name)
        if (method, verb) == ("POST", ":addItems"):
            return self._change(name, body, add=True)
        if (method, verb) == ("POST", ":removeItems"):
            return self._change(name, body, add=False)

        return error(404, "NOT_FOUND", "no such method")

    def _token(self, body: str) -> EdgeResponse:
        form = {key: values[0] for key, values in parse_qs(body).items()}
        jwt = form.get("assertion", "").split(".")

        if form.get("grant_type") != "urn:ietf:params:oauth:grant-type:jwt-bearer" or len(jwt) != 3:
            return EdgeResponse(
                400, '{"error": "invalid_grant", "error_description": "Invalid grant"}'
            )

        valid = verifies(f"{jwt[0]}.{jwt[1]}".encode(), _decode(jwt[2]))
        header = json.loads(_decode(jwt[0]))
        claims = json.loads(_decode(jwt[1]))

        if not valid or header != {"alg": "RS256", "typ": "JWT"}:
            return EdgeResponse(
                400, '{"error": "invalid_grant", "error_description": "Invalid JWT Signature."}'
            )

        self.assertions.append(claims)

        return EdgeResponse(
            200,
            json.dumps(
                {"access_token": TOKEN, "expires_in": self.expires_in, "token_type": "Bearer"}
            ),
        )

    def _group(self, name: str) -> EdgeResponse:
        group = self.groups[name]
        answer: dict[str, object] = {
            "name": f"projects/{PROJECT}/locations/global/addressGroups/{name}",
            "createTime": "2026-12-01T00:00:00.000000Z",
            "updateTime": "2026-12-01T00:00:00.000000Z",
            "type": group["type"],
            "capacity": group["capacity"],
            "purpose": ["CLOUD_ARMOR"],
            "selfLink": f"https://networksecurity.googleapis.com/v1/projects/{PROJECT}"
            f"/locations/global/addressGroups/{name}",
        }

        if group["items"]:
            answer["items"] = group["items"]

        return EdgeResponse(200, json.dumps(answer))

    def _change(self, name: str, body: str, add: bool) -> EdgeResponse:
        items = self.items(name)

        for item in json.loads(body).get("items", []):
            items = [*items, item] if add else [held for held in items if held != item]

        self.groups[name]["items"] = items
        operation = (
            f"projects/{PROJECT}/locations/global/operations/operation-{len(self._operations) + 1}"
        )
        self._operations[operation] = self.pending_polls

        return self._operation_answer(operation)

    def _operation(self, name: str) -> EdgeResponse:
        if name not in self._operations:
            return error(404, "NOT_FOUND", "operation not found")

        self._operations[name] -= 1

        return self._operation_answer(name)

    def _operation_answer(self, name: str) -> EdgeResponse:
        answer: dict[str, object] = {
            "name": name,
            "metadata": {
                "@type": "type.googleapis.com/google.cloud.common.OperationMetadata",
                "verb": "update",
            },
        }

        if self._operations[name] <= 0:
            answer["done"] = True

            if self.fail_with is None:
                answer["response"] = {
                    "@type": "type.googleapis.com/google.cloud.networksecurity.v1.AddressGroup"
                }
            else:
                answer["error"] = {"code": 9, "message": self.fail_with}

        return EdgeResponse(200, json.dumps(answer))


def error(status: int, code: str, message: str) -> EdgeResponse:
    return EdgeResponse(
        status, json.dumps({"error": {"code": status, "message": message, "status": code}})
    )
