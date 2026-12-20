"""The errors an ``HttpClient`` raises (PHP: the PSR-18 exception interfaces)."""


class HttpClientError(Exception):
    """The request could not be sent or answered (PSR-18 ``ClientExceptionInterface``).

    A response with any status, 4xx and 5xx included, is not an error.
    """


class NetworkError(HttpClientError):
    """The network failed: no connection, a timeout, a broken TLS handshake.

    PSR-18 ``NetworkExceptionInterface``.
    """


class RequestError(HttpClientError):
    """The request itself is unusable: a bad URL or scheme (``RequestExceptionInterface``)."""
