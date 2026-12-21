"""The errors an ``HttpClient`` raises (PHP: the PSR-18 exception interfaces)."""


class HttpClientError(Exception):
    """The request could not be sent or answered (PSR-18 ``ClientExceptionInterface``).

    A response with any status, 4xx and 5xx included, is not an error.
    """


class NetworkError(HttpClientError):
    """The network failed: no connection, a timeout, a broken TLS handshake.

    PSR-18 ``NetworkExceptionInterface``.
    """


class ResponseTooLarge(NetworkError):
    """The response was longer than the client reads; ``limit`` is that length in bytes."""

    def __init__(self, limit: int) -> None:
        """``limit``: the most bytes the client reads."""
        super().__init__(f"The HTTP response is larger than {limit} bytes.")
        self.limit = limit

    def __reduce__(self) -> tuple[type["ResponseTooLarge"], tuple[int]]:
        """Pickled with its limit, not from ``args`` (the message, which it words itself)."""
        return (type(self), (self.limit,))


class RequestError(HttpClientError):
    """The request itself is unusable: a bad URL or scheme (``RequestExceptionInterface``)."""
