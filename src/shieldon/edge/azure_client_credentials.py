"""An Entra ID app registration signing in with its client secret."""

import re
from typing import Final, final

from shieldon.alerts.secret import Secret
from shieldon.contracts.clock import Clock
from shieldon.contracts.edge_http import EdgeHttp
from shieldon.edge._url import build_query, rawurlencode
from shieldon.edge.access_token import AccessToken
from shieldon.edge.invalid_edge_setting import InvalidEdgeSetting

_TENANT: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9.-]{0,252}")
_GUID: Final = re.compile(r"[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}")
_SECRET: Final = re.compile(r"[\x21-\x7e]{1,512}")


@final
class AzureClientCredentials:
    """An Entra ID app registration signing in with its client secret.

    By the OAuth 2.0 client credentials flow
    (https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-client-creds-grant-flow):
    POST https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token with
    client_id, client_secret, scope "https://management.azure.com/.default"
    and grant_type client_credentials. The access token is kept and reused
    until a minute before it expires; the client secret is kept in a Secret
    and redacted from every error.
    """

    LOGIN: Final = "https://login.microsoftonline.com/"
    SCOPE: Final = "https://management.azure.com/.default"

    __slots__ = ("_client_secret", "_provider", "_token", "client_id", "tenant_id")

    def __init__(
        self, tenant_id: str, client_id: str, client_secret: str, provider: str = "Azure WAF"
    ) -> None:
        """``tenant_id`` is the directory's id (a GUID) or one of its domains.

        ("contoso.onmicrosoft.com"); ``client_id`` the app's application
        (client) id, a GUID; ``provider`` names the service in errors
        (AzureWafPolicy.PROVIDER). Raises InvalidEdgeSetting when the
        tenant, the client id or the secret is malformed; the message never
        quotes the secret.
        """
        if _TENANT.fullmatch(tenant_id) is None:
            msg = "The Azure tenant id must be a GUID or a domain name."
            raise InvalidEdgeSetting(msg, "azure_tenant_id")

        if _GUID.fullmatch(client_id) is None:
            msg = "The Azure client id must be a GUID."
            raise InvalidEdgeSetting(msg, "azure_client_id")

        if _SECRET.fullmatch(client_secret) is None:
            msg = "The Azure client secret must be printable ASCII without spaces."
            raise InvalidEdgeSetting(msg, "azure_client_secret")

        self.tenant_id = tenant_id
        self.client_id = client_id
        self._client_secret = Secret(client_secret)
        self._provider = provider
        self._token: AccessToken | None = None

    def access_token(self, http: EdgeHttp, clock: Clock) -> str:
        """An access token for Azure Resource Manager.

        Signs in when the one kept has expired or is about to. Raises
        EdgeSyncFailed when Entra ID refuses the credentials or cannot be
        reached.
        """
        now = clock.now()

        if self._token is None or not self._token.is_fresh_at(now):
            body = build_query(
                {
                    "client_id": self.client_id,
                    "client_secret": self._client_secret.reveal(),
                    "scope": self.SCOPE,
                    "grant_type": "client_credentials",
                }
            )
            response = http.send(
                self._provider,
                "POST",
                self.LOGIN + rawurlencode(self.tenant_id) + "/oauth2/v2.0/token",
                {
                    "Content-Type": "application/x-www-form-urlencoded",
                    "Accept": "application/json",
                },
                body,
            )
            self._token = AccessToken.from_response(
                self._provider, response, now, [self._client_secret.reveal()]
            )

        return self._token.value.reveal()
