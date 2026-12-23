"""What the System page says of the install that the panel's own stores cannot tell."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import final


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class SystemFacts:
    """What the System page says of the install that the panel's stores cannot tell.

    ``shieldon.config.build()`` fills it from the configuration; panel
    options made in code leave it empty, and the page then names the
    stores' types instead.

    - ``database``: ``database.driver`` (``memory``, ``sqlite``, ``mysql``,
      ``pgsql``); ``prefix`` its tables' prefix.
    - ``counters`` and ``sessions``: ``counters.driver`` and
      ``panel.sessions.driver`` (``database``, ``cache``, ``memory``).
    - ``variables``: by configuration key, the environment variable that
      can set it and the value in force (``ShieldonConfig``'s
      ``ENVIRONMENT``); a secret's value is only shown as set or not.
    - ``config_file``: the file the configuration was read from, when it was.
    """

    database: str | None = None
    prefix: str | None = None
    counters: str | None = None
    sessions: str | None = None
    variables: Mapping[str, tuple[str, object]] = field(default_factory=dict)
    config_file: str | None = None
