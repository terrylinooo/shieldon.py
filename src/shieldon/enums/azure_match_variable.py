"""Which client address a Front Door WAF rule compares."""

from enum import StrEnum


class AzureMatchVariable(StrEnum):
    """Which client address a Front Door WAF rule compares.

    SocketAddr, the address that connected to Front Door (passed on as
    X-Azure-SocketIP and appended as the rightmost X-Forwarded-For entry), or
    RemoteAddr, the original client address (X-Azure-ClientIP, taken from
    X-Forwarded-For), which the client can write. It must agree with the header
    Shieldon reads the client IP from. Application Gateway rules have
    RemoteAddr only, the address of the connection.
    """

    SOCKET_ADDR = "SocketAddr"
    REMOTE_ADDR = "RemoteAddr"
