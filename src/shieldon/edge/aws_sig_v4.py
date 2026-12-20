"""AWS Signature Version 4 for a request in the Authorization header."""

import hashlib
import hmac
import re
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Final, final
from urllib.parse import SplitResult, urlsplit

from shieldon import _php
from shieldon.alerts.secret import Secret
from shieldon.edge._url import rawurldecode, rawurlencode
from shieldon.edge.invalid_edge_setting import InvalidEdgeSetting

_ACCESS_KEY: Final = re.compile(r"[A-Za-z0-9_]{1,128}")
_SECRET_KEY: Final = re.compile(r"[\x21-\x7e]{1,256}")
_SESSION_TOKEN: Final = re.compile(r"[\x21-\x7e]{1,4096}")
_REGION: Final = re.compile(r"[a-z]{2}(-[a-z]+)+-[0-9]{1,2}")
_SERVICE: Final = re.compile(r"[a-z0-9-]{1,64}")
_SPACES: Final = re.compile(r" +")


@final
class AwsSigV4:
    """AWS Signature Version 4 for a request in the Authorization header.

    As the AWS documentation describes it
    (https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_sigv-create-signed-request.html),
    checked against the AWS test suite (tests/edge/test_aws_sig_v4.py).

    Every header given is signed, with the host and X-Amz-Date (and
    X-Amz-Security-Token for temporary credentials). The body's SHA-256 is
    part of the canonical request but not sent as a header, as the
    services other than S3 expect.
    """

    ALGORITHM: Final = "AWS4-HMAC-SHA256"

    __slots__ = ("_secret_access_key", "_session_token", "access_key_id", "region", "service")

    def __init__(
        self,
        access_key_id: str,
        secret_access_key: str,
        region: str,
        service: str,
        session_token: str | None = None,
    ) -> None:
        """``access_key_id`` is "AKIA..." or, for temporary credentials, "ASIA...".

        ``session_token`` is for temporary credentials (an assumed role).
        Raises InvalidEdgeSetting when a credential, the region or the
        service is malformed; the message never quotes a secret.
        """
        if _ACCESS_KEY.fullmatch(access_key_id) is None:
            msg = "The AWS access key id must be 1 to 128 letters and digits."
            raise InvalidEdgeSetting(msg, "aws_access_key_id")

        if _SECRET_KEY.fullmatch(secret_access_key) is None:
            msg = "The AWS secret access key must be printable ASCII without spaces."
            raise InvalidEdgeSetting(msg, "aws_secret_access_key")

        if session_token is not None and _SESSION_TOKEN.fullmatch(session_token) is None:
            msg = "The AWS session token must be printable ASCII without spaces."
            raise InvalidEdgeSetting(msg, "aws_session_token")

        if _REGION.fullmatch(region) is None:
            msg = 'The AWS region must look like "us-east-1".'
            raise InvalidEdgeSetting(msg, "aws_region")

        if _SERVICE.fullmatch(service) is None:
            msg = "The AWS service name must be lower-case letters, digits and hyphens."
            raise InvalidEdgeSetting(msg)

        self.access_key_id = access_key_id
        self.region = region
        self.service = service
        self._secret_access_key = Secret(secret_access_key)
        self._session_token = None if session_token is None else Secret(session_token)

    def sign(
        self, method: str, url: str, headers: Mapping[str, str], body: str, now: datetime
    ) -> dict[str, str]:
        """The headers to send.

        ``headers`` with X-Amz-Date, X-Amz-Security-Token for temporary
        credentials, and Authorization. Every header given is signed; the
        host is taken from ``url``.
        """
        now = now.astimezone(UTC)
        date = now.strftime("%Y%m%dT%H%M%SZ")
        day = now.strftime("%Y%m%d")
        signed_headers = dict(headers)
        signed_headers["X-Amz-Date"] = date

        if self._session_token is not None:
            signed_headers["X-Amz-Security-Token"] = self._session_token.reveal()

        canonical, signed = self.canonical_request(method, url, signed_headers, body)
        scope = f"{day}/{self.region}/{self.service}/aws4_request"
        to_sign = "\n".join((self.ALGORITHM, date, scope, _sha256(canonical)))

        key = _hmac(("AWS4" + self._secret_access_key.reveal()).encode(), day)
        key = _hmac(key, self.region)
        key = _hmac(key, self.service)
        key = _hmac(key, "aws4_request")

        signed_headers["Authorization"] = (
            f"{self.ALGORITHM} Credential={self.access_key_id}/{scope}, "
            f"SignedHeaders={signed}, Signature={_hmac(key, to_sign).hex()}"
        )

        return signed_headers

    @staticmethod
    def canonical_request(
        method: str, url: str, headers: Mapping[str, str], body: str
    ) -> tuple[str, str]:
        """The canonical request and the signed header names of a request.

        The host is added from ``url`` when ``headers`` lack it.
        """
        parts = _parse_url(url)
        path = parts.path if parts is not None and parts.path != "" else "/"
        query = parts.query if parts is not None else ""

        canonical_headers: dict[str, str] = {}

        for name, value in headers.items():
            canonical_headers[_php.lower(name)] = _php.trim(_SPACES.sub(" ", value))

        if "host" not in canonical_headers and parts is not None and parts.hostname:
            host = _php.lower(parts.hostname)
            host = f"[{host}]" if ":" in host else host
            canonical_headers["host"] = host + ("" if parts.port is None else f":{parts.port}")

        names = sorted(canonical_headers, key=_php.utf8_bytes)
        signed = ";".join(names)
        lines = "".join(f"{name}:{canonical_headers[name]}\n" for name in names)

        canonical = "\n".join(
            (
                _php.upper(method),
                _canonical_path(path),
                _canonical_query(query),
                lines,
                signed,
                _sha256(body),
            )
        )

        return canonical, signed


def _parse_url(url: str) -> SplitResult | None:
    """PHP's parse_url(), or None where it fails ("http:///host", a bad port)."""
    try:
        parts = urlsplit(url)
        _ = parts.port
    except ValueError:
        return None

    if parts.scheme and parts.netloc == "" and url[len(parts.scheme) + 1 :].startswith("///"):
        return None

    return parts


def _canonical_path(path: str) -> str:
    """Each segment of the path URI-encoded once more, as every service but S3 expects."""
    return "/".join(rawurlencode(segment) for segment in path.split("/"))


def _canonical_query(query: str) -> str:
    """The parameters encoded by RFC 3986 and sorted by name, then value."""
    if query == "":
        return ""

    pairs: list[tuple[str, str]] = []

    for pair in query.split("&"):
        name, _, value = pair.partition("=")
        pairs.append((rawurlencode(rawurldecode(name)), rawurlencode(rawurldecode(value))))

    return "&".join(f"{name}={value}" for name, value in sorted(pairs))


def _sha256(text: str) -> str:
    return hashlib.sha256(_php.utf8_bytes(text)).hexdigest()


def _hmac(key: bytes, message: str) -> bytes:
    return hmac.new(key, _php.utf8_bytes(message), hashlib.sha256).digest()
