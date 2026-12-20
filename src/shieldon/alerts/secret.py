"""A webhook URL, bot token or API token, kept out of what Python would print or store."""

from typing import Final, NoReturn, Self, final

_REFUSED: Final = (
    "A secret (a webhook URL, bot token or API token) is not serialized;"
    " build its owner again from the configuration."
)


@final
class Secret:
    """A webhook URL, bot token or API token, kept out of what Python would print or store.

    The alert senders and the edge drivers keep theirs in one. ``repr()``
    and ``str()`` show "[redacted]", and pickling is refused (``TypeError``),
    since the pickled value would hold the secret in clear, for a cache or
    a debugging tool to keep: build the sender again from the configuration
    instead. ``copy.copy()`` and ``copy.deepcopy()`` give the same object,
    which never changes. ``vars()`` and the debugger can still reach the
    value; keep senders out of them. A sender of your own keeps its secret
    in one too, and is covered the same way.
    """

    __slots__ = ("_value",)

    def __init__(self, value: str) -> None:
        self._value = value

    def reveal(self) -> str:
        """The secret itself, for the request that needs it; never log it."""
        return self._value

    def __repr__(self) -> str:
        return "Secret('[redacted]')"

    def __str__(self) -> str:
        return "[redacted]"

    def __reduce_ex__(self, protocol: object) -> NoReturn:
        """Refuse pickling (PHP's ``__serialize()``): the state would hold the secret."""
        raise TypeError(_REFUSED)

    def __copy__(self) -> Self:
        return self

    def __deepcopy__(self, memo: dict[int, object]) -> Self:
        return self
