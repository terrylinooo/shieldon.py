"""A Google Cloud service account, from its JSON key, signing in with a JWT."""

import base64
import re
from collections.abc import Callable
from typing import Final, final

from shieldon.alerts.secret import Secret
from shieldon.clock.timestamp import Timestamp
from shieldon.contracts.clock import Clock
from shieldon.contracts.edge_http import EdgeHttp
from shieldon.edge._rsa import load_private_key
from shieldon.edge._url import build_query
from shieldon.edge.access_token import AccessToken
from shieldon.edge.edge_json import EdgeJson
from shieldon.edge.invalid_edge_setting import InvalidEdgeSetting

_EMAIL: Final = re.compile(r"[^@\s]+@[^@\s]+")


@final
class GoogleServiceAccount:
    """A Google Cloud service account, from its JSON key, signing in with a JWT.

    As Google documents it
    (https://developers.google.com/identity/protocols/oauth2/service-account#httprest):
    a JWT with the claims iss (the account's email), scope, aud
    (TOKEN_URI), iat and exp (at most an hour later), signed RS256 with the
    key's private key, is exchanged at TOKEN_URI (grant_type
    urn:ietf:params:oauth:grant-type:jwt-bearer) for an access token, which
    is kept and reused until a minute before it expires.

    The RS256 signature is made in pure Python (Python's standard library
    has no RSA): RSASSA-PKCS1-v1_5 with SHA-256, blinded. The private key is
    kept in a Secret. The key file's own token_uri is not followed: the
    token is always asked of Google's endpoint.

    ``signer`` (Python only) signs elsewhere instead: a callable that takes
    the JWT's signing input and returns its RS256 signature, e.g. with the
    ``cryptography`` package, a KMS or HSM key, or IAM's signBlob. The key
    file's private_key is then neither required nor read, and the signature
    is sent as the signer returns it.
    """

    TOKEN_URI: Final = "https://oauth2.googleapis.com/token"  # noqa: S105 - a URL, no secret
    SCOPE: Final = "https://www.googleapis.com/auth/cloud-platform"
    # How long a JWT asks to be valid: Google's maximum.
    LIFETIME: Final = 3600

    __slots__ = (
        "_private_key",
        "_provider",
        "_signer",
        "_token",
        "client_email",
        "project_id",
    )

    def __init__(
        self,
        json: str,
        provider: str = "Google Cloud Armor",
        *,
        signer: Callable[[bytes], bytes] | None = None,
    ) -> None:
        """``json`` is the service account's JSON key, as Google hands it out.

        ``provider`` names the service in errors (GoogleAddressGroups.PROVIDER).
        ``signer``: see the class. Raises InvalidEdgeSetting when it is not a
        service account key or, without a signer, its private key cannot be
        read; the message never quotes the key.
        """
        key = EdgeJson.decode(json)
        email = EdgeJson.get(key, "client_email")
        pem = EdgeJson.get(key, "private_key")
        project = EdgeJson.get(key, "project_id")

        if (
            not isinstance(key, dict)
            or key.get("type") != "service_account"
            or not isinstance(email, str)
            or _EMAIL.fullmatch(email) is None
            or (signer is None and not isinstance(pem, str))
        ):
            msg = "The Google credentials must be a service account's JSON key."
            raise InvalidEdgeSetting(msg, "google_credentials")

        if signer is None and (not isinstance(pem, str) or load_private_key(pem) is None):
            msg = "The private key of the Google service account cannot be read."
            raise InvalidEdgeSetting(msg, "google_credentials")

        self.client_email = email
        # The key's project_id, or None.
        self.project_id = project if isinstance(project, str) and project != "" else None
        self._private_key = Secret(pem) if signer is None and isinstance(pem, str) else None
        self._signer = signer
        self._provider = provider
        self._token: AccessToken | None = None

    def access_token(self, http: EdgeHttp, clock: Clock) -> str:
        """An access token for the Google Cloud APIs.

        Signs in when the one kept has expired or is about to. Raises
        EdgeSyncFailed when Google refuses the key or cannot be reached.
        """
        now = clock.now()

        if self._token is None or not self._token.is_fresh_at(now):
            body = build_query(
                {
                    "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                    "assertion": self.assertion(Timestamp.of(now)),
                }
            )
            response = http.send(
                self._provider,
                "POST",
                self.TOKEN_URI,
                {
                    "Content-Type": "application/x-www-form-urlencoded",
                    "Accept": "application/json",
                },
                body,
            )
            self._token = AccessToken.from_response(self._provider, response, now)

        return self._token.value.reveal()

    def assertion(self, issued_at: int) -> str:
        """The signed JWT that asks for a token, issued at ``issued_at``."""
        header = _base64url(EdgeJson.encode({"alg": "RS256", "typ": "JWT"}).encode())
        claims = _base64url(
            EdgeJson.encode(
                {
                    "iss": self.client_email,
                    "scope": self.SCOPE,
                    "aud": self.TOKEN_URI,
                    "iat": issued_at,
                    "exp": issued_at + self.LIFETIME,
                }
            ).encode()
        )
        signing_input = f"{header}.{claims}"

        signature = self._sign(signing_input.encode())

        return f"{signing_input}.{_base64url(signature)}"

    def _sign(self, data: bytes) -> bytes:
        """The RS256 signature of ``data``, by the signer or the key file's private key."""
        if self._signer is not None:
            return self._signer(data)

        # The key was read when the account was built.
        key = None if self._private_key is None else load_private_key(self._private_key.reveal())

        return b"" if key is None else key.sign_sha256(data)


def _base64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")
