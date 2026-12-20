"""Answers every post with a fixed reply and records what was posted."""

from collections.abc import Mapping
from typing import final


@final
class FakeFormPoster:
    """A ``FormPoster`` that answers every post with ``reply``."""

    def __init__(
        self, reply: dict[str, object] | None = None, *, unreachable: bool = False
    ) -> None:
        self.posts: list[tuple[str, dict[str, str]]] = []
        self.reply: dict[str, object] | None = (
            None if unreachable else ({"success": True} if reply is None else reply)
        )

    def post(self, url: str, fields: Mapping[str, str]) -> dict[str, object] | None:
        self.posts.append((url, dict(fields)))
        return self.reply
