"""Two readings of a request path."""

import re
from typing import Final, final
from urllib.parse import unquote

_QUERY: Final = re.compile(r"[?#]")


@final
class RequestPath:
    """Two readings of a request path, which components compare (Component.matches()).

    - ``routed()``: what Laravel's router matches (its UriValidator): the raw
      path with its trailing "/" trimmed, then decoded once. "/%61dmin" and
      "/admin/" are "/admin", but a leading "//", "." and ".." segments stay,
      and so does a "/" that was encoded ("/admin%2F" is "/admin/",
      "/%2Fadmin" is "//admin"): the router routes none of them to "admin",
      and a catch-all route still answers them. Other routers may read a path
      differently; an allow needs both readings to match, so that stays on
      the safe side.
    - ``normalize()``: the path as it would be once resolved, which a web
      server, a proxy or the app itself may do: also without "//", "." or
      "..", so "/x/../admin" is "/admin".

    Both take the raw path (still percent-encoded, as in REQUEST_URI),
    percent-decode it once (as the router does, so "%2561" stays "%61") and
    drop anything from "?" or "#" on, and both start with "/". For a path
    without "//", ".", ".." or an encoded "/", they are the same.

    Decoding is PHP's rawurldecode(): "+" stays "+", and a byte sequence that
    is not UTF-8 is kept as surrogate escapes (``errors="surrogateescape"``),
    so no byte is lost or replaced.
    """

    @staticmethod
    def routed(path: str) -> str:
        path = _before_query(path).rstrip("/")
        return _decode(path or "/")

    @staticmethod
    def normalize(path: str) -> str:
        segments: list[str] = []

        for segment in _decode(_before_query(path)).split("/"):
            if segment in {"", "."}:
                continue
            if segment == "..":
                if segments:
                    segments.pop()
                continue
            segments.append(segment)

        return "/" + "/".join(segments)


def _before_query(path: str) -> str:
    return _QUERY.split(path, maxsplit=1)[0]


def _decode(path: str) -> str:
    return unquote(path, errors="surrogateescape")
