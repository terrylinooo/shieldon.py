"""An edge provider's answer, as EdgeHttp returns it, whatever its status."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import final

from shieldon import _php
from shieldon.edge.edge_json import EdgeJson, Json


@final
@dataclass(frozen=True, slots=True)
class EdgeResponse:
    """An edge provider's answer, as EdgeHttp returns it, whatever its status.

    ``body`` is the answer as text (``UrllibEdgeHttp`` decodes UTF-8, a byte
    that is not UTF-8 kept as a surrogate escape); ``headers`` have
    lower-case names, a repeated header joined with ", ".
    """

    status: int
    body: str = ""
    headers: Mapping[str, str] = field(default_factory=dict)

    # Compared by value but not hashable: its headers are a mapping.
    __hash__ = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        object.__setattr__(self, "headers", MappingProxyType(dict(self.headers)))

    def is_successful(self) -> bool:
        return 200 <= self.status < 300

    def json(self) -> Json | None:
        """The body decoded as a JSON object or array, or None when it is not one.

        As ``json_decode($body, true)``: a dict for an object, a list for an
        array.
        """
        return EdgeJson.decode(self.body)

    def header(self, name: str) -> str | None:
        return self.headers.get(_php.lower(name))
