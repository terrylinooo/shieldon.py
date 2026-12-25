"""Where everything is stored, chosen by configuration (PHP: config/shieldon.php)."""

import dataclasses
import json
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import ClassVar, Final, Self, cast, final

from shieldon.config.config_error import ConfigError
from shieldon.contracts.cache import Cache
from shieldon.contracts.sql_connection import SqlConnection
from shieldon.enums.database_driver import DatabaseDriver
from shieldon.enums.panel_locale import PanelLocale
from shieldon.enums.store_driver import StoreDriver
from shieldon.panel.options import (
    check_cookie_name,
    check_path,
    check_secret_key,
    check_session_minutes,
)
from shieldon.storage.sql.database import Database

# A connection, or a function of no argument that opens one.
type ConnectionSource = SqlConnection | Callable[[], SqlConnection]

# The environment variables, by the dotted key each one sets.
ENVIRONMENT: Final = {
    "database.driver": "SHIELDON_DB_DRIVER",
    "database.path": "SHIELDON_DB_PATH",
    "database.prefix": "SHIELDON_DB_PREFIX",
    "counters.driver": "SHIELDON_COUNTERS_DRIVER",
    "panel.sessions.driver": "SHIELDON_PANEL_SESSIONS_DRIVER",
    "panel.path": "SHIELDON_PANEL_PATH",
    "panel.secret_key": "SHIELDON_PANEL_SECRET_KEY",
    "panel.session_minutes": "SHIELDON_PANEL_SESSION_MINUTES",
}

# The keys whose values are the application's objects, never in JSON or the environment.
OBJECT_KEYS: Final = ("database.connection", "counters.cache", "panel.sessions.cache")

# The keys each section takes.
_SECTIONS: Final[dict[str, frozenset[str]]] = {
    "": frozenset({"database", "counters", "panel"}),
    "database": frozenset({"driver", "path", "connection", "prefix"}),
    "counters": frozenset({"driver", "cache"}),
    "panel": frozenset(
        {
            "path",
            "secret_key",
            "session_minutes",
            "secure_cookie",
            "cookie_name",
            "app_name",
            "locale",
            "logo_url",
            "sessions",
        }
    ),
    "panel.sessions": frozenset({"driver", "cache"}),
}


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class DatabaseConfig:
    """``database``: where the rules, logs, settings, edge state and the panel's tables are.

    - ``driver``: ``memory`` (everything in the process: tests and demos
      only, nothing survives a restart), ``sqlite`` (a file the library
      opens with sqlite3), ``mysql`` or ``pgsql`` (on the application's
      connection). Without one: ``sqlite`` when ``path`` is set,
      ``memory`` otherwise.
    - ``path``: the SQLite file (``sqlite`` only); made, readable by its
      owner alone, when missing.
    - ``connection``: a DB-API 2.0 connection, or a function of no
      argument returning one, not in autocommit mode; required for
      ``mysql`` and ``pgsql``, and taken by ``sqlite`` in place of a path.
      ``build()`` calls a function once and keeps the one connection for
      the life of the ``Setup``: reconnecting and pooling are the
      application's. It stays the application's: the library never
      closes it (a function's is ``Setup.database.connection``).
    - ``prefix``: the tables' prefix, ``shieldon_``.
    """

    driver: DatabaseDriver | str | None = None
    path: str | None = None
    connection: ConnectionSource | None = field(default=None, repr=False, compare=False)
    prefix: str = "shieldon_"

    def __post_init__(self) -> None:
        """Raise ConfigError for an unknown driver, a bad prefix, or what the driver lacks."""
        path = self.path or None
        object.__setattr__(self, "path", path)
        driver = self._resolve(path)
        object.__setattr__(self, "driver", driver)

        try:
            Database.check_prefix(self.prefix)
        except ValueError as error:
            raise ConfigError(f"database.prefix: {error}", "database.prefix") from error

        if driver is DatabaseDriver.MEMORY:
            for key, value in (("path", path), ("connection", self.connection)):
                if value is not None:
                    msg = (
                        f"database.{key} is not used by driver memory, which keeps everything "
                        "in the process."
                    )
                    raise ConfigError(msg, f"database.{key}")
        elif driver is DatabaseDriver.SQLITE:
            self._check_sqlite(path)
        elif self.connection is None:
            msg = (
                f"database.connection is required for driver {driver}: "
                "the application opens it with its driver."
            )
            raise ConfigError(msg, "database.connection")
        elif path is not None:
            msg = f"database.path is only for driver sqlite, not {driver}."
            raise ConfigError(msg, "database.path")

    def _resolve(self, path: str | None) -> DatabaseDriver:
        if self.driver is not None and self.driver != "":
            return _enum(DatabaseDriver, self.driver, "database.driver")

        if self.connection is not None and path is None:
            msg = "database.driver is required with a database.connection: mysql, pgsql or sqlite."
            raise ConfigError(msg, "database.driver")

        return DatabaseDriver.SQLITE if path is not None else DatabaseDriver.MEMORY

    def _check_sqlite(self, path: str | None) -> None:
        if path is None and self.connection is None:
            msg = "database.path is required for driver sqlite (or give database.connection)."
            raise ConfigError(msg, "database.path")

        if path is not None and self.connection is not None:
            msg = "database.path and database.connection exclude each other: give one."
            raise ConfigError(msg, "database.path")

    @property
    def kind(self) -> DatabaseDriver:
        """``driver``, after ``__post_init__`` resolved and checked it."""
        return cast(DatabaseDriver, self.driver)


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class CountersConfig:
    """``counters``: where the filters' and the CAPTCHAs' counters are.

    - ``driver``: ``database`` (the database's ``counters`` table), ``cache``
      (``cache``: a ``Cache`` of the application, such as a Redis
      adapter) or ``memory``; without one, ``database``, or ``memory``
      when the database is ``memory``. ``database`` means wherever
      ``database.driver`` keeps things: in the process for ``memory``.

    ``ShieldonConfig`` resolves ``driver`` for its database: read it, typed,
    as ``kind``.
    """

    KEY: ClassVar[str] = "counters"

    driver: StoreDriver | str | None = None
    cache: Cache | None = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        """Raise ConfigError for an unknown driver, or a cache without the cache driver."""
        object.__setattr__(self, "driver", _store(self.driver, self.cache, self.KEY))

    @property
    def kind(self) -> StoreDriver:
        """``driver``, resolved; ``database`` outside a ``ShieldonConfig``, which sets it."""
        return StoreDriver.DATABASE if self.driver is None else StoreDriver(self.driver)


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class SessionsConfig:
    """``panel.sessions``: where the admin panel's sessions are; as ``counters``."""

    KEY: ClassVar[str] = "panel.sessions"

    driver: StoreDriver | str | None = None
    cache: Cache | None = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        """Raise ConfigError for an unknown driver, or a cache without the cache driver."""
        object.__setattr__(self, "driver", _store(self.driver, self.cache, self.KEY))

    @property
    def kind(self) -> StoreDriver:
        """``driver``, resolved; ``database`` outside a ``ShieldonConfig``, which sets it."""
        return StoreDriver.DATABASE if self.driver is None else StoreDriver(self.driver)


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class PanelConfig:
    """``panel``: the admin panel's options (``PanelOptions``) and where its sessions are.

    ``secret_key`` may be left out where the panel is not served (the
    ``shieldon`` command needs none); serving it then raises ConfigError.
    The panel's accounts, two-factor policy and rate limits are in the
    database.
    """

    secret_key: str | None = field(default=None, repr=False)
    path: str = "/shieldon"
    session_minutes: int = 30
    secure_cookie: bool = True
    cookie_name: str = "shieldon_session"
    app_name: str = "Shieldon"
    locale: PanelLocale | str = PanelLocale.ENGLISH
    logo_url: str | None = None
    sessions: SessionsConfig = field(default_factory=SessionsConfig)

    def __post_init__(self) -> None:
        """Raise ConfigError naming the option PanelOptions would refuse."""
        secret_key = self.secret_key or None
        object.__setattr__(self, "secret_key", secret_key)

        checks: list[tuple[str, Callable[[], None]]] = [
            ("path", lambda: check_path(self.path)),
            ("cookie_name", lambda: check_cookie_name(self.cookie_name)),
            ("session_minutes", lambda: check_session_minutes(self.session_minutes)),
        ]
        if secret_key is not None:
            checks.insert(0, ("secret_key", lambda: check_secret_key(secret_key)))

        for key, check in checks:
            try:
                check()
            except ValueError as error:
                raise ConfigError(f"panel.{key}: {error}", f"panel.{key}") from error

        object.__setattr__(self, "locale", _enum(PanelLocale, self.locale, "panel.locale"))


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class ShieldonConfig:
    """Where everything is stored, and the admin panel's options (PHP: config/shieldon.php).

    Build the stores, the firewall's pieces and the panel from it with
    ``shieldon.config.build()``. Load it from a mapping, a JSON text or
    file and the environment, with the same keys (snake_case), or make it
    in code. The precedence is the configuration, then the environment
    variables (``ENVIRONMENT``), then the defaults: a key the
    configuration sets is never taken from the environment, and one it
    leaves out is. Two exceptions keep the environment from describing
    half of another database: when the configuration gives
    ``database.path``, the environment's ``database.driver`` is not used;
    when it gives ``database.connection`` or a ``database.driver`` other
    than ``sqlite``, neither is the environment's ``database.path``.

    Every section's ``driver`` is resolved once built, and read typed as
    ``kind``: ``database.kind``, ``counters.kind``, ``panel.sessions.kind``.
    Code that builds a configuration of its own passes ``env={}`` to
    ``from_mapping()``/``from_file()`` to read no ``SHIELDON_*`` variable.
    """

    database: DatabaseConfig = field(default_factory=DatabaseConfig)
    counters: CountersConfig = field(default_factory=CountersConfig)
    panel: PanelConfig = field(default_factory=PanelConfig)

    def __post_init__(self) -> None:
        """Resolve ``counters.driver`` and ``panel.sessions.driver`` for the database."""
        default = (
            StoreDriver.MEMORY
            if self.database.kind is DatabaseDriver.MEMORY
            else StoreDriver.DATABASE
        )

        if self.counters.driver is None:
            object.__setattr__(self, "counters", dataclasses.replace(self.counters, driver=default))

        sessions = self.panel.sessions
        if sessions.driver is None:
            sessions = dataclasses.replace(sessions, driver=default)
            object.__setattr__(self, "panel", dataclasses.replace(self.panel, sessions=sessions))

    @classmethod
    def from_mapping(cls, data: Mapping[str, object], env: Mapping[str, str] | None = None) -> Self:
        """The configuration of ``data`` (as ``config/shieldon.php``'s array), over ``env``.

        ``env`` is ``os.environ`` by default; pass ``{}`` to read nothing
        from it. Values may be the application's objects
        (``database.connection``, ``counters.cache``,
        ``panel.sessions.cache``). Raises ConfigError for an unknown key, a
        value of the wrong type or one refused.
        """
        merged, sources = _environment(os.environ if env is None else env, data)
        _overlay(merged, data, "")

        try:
            return cls._parse(merged)
        except ConfigError as error:
            note = _source_note(error.key, sources)
            if note is None:
                raise

            raise ConfigError(f"{error} ({note})", error.key) from error

    @classmethod
    def from_json(
        cls,
        text: str | bytes,
        env: Mapping[str, str] | None = None,
        objects: Mapping[str, object] | None = None,
    ) -> Self:
        """The configuration of a JSON object, with the application's ``objects`` by dotted key.

        JSON cannot hold a connection or a cache: give them in ``objects``,
        such as ``{"database.connection": connect}``. Raises ConfigError for
        JSON that is not an object, and as ``from_mapping()``.
        """
        return cls.from_mapping(_with_objects(parse_json(text), objects or {}), env)

    @classmethod
    def from_file(
        cls,
        path: str | os.PathLike[str],
        env: Mapping[str, str] | None = None,
        objects: Mapping[str, object] | None = None,
    ) -> Self:
        """The configuration in a JSON file, as ``from_json()``; ConfigError if it is unreadable."""
        return cls.from_mapping(_with_objects(read_file(path), objects or {}), env)

    @classmethod
    def from_env(
        cls, env: Mapping[str, str] | None = None, objects: Mapping[str, object] | None = None
    ) -> Self:
        """The configuration of the environment variables (``ENVIRONMENT``) and ``objects``."""
        return cls.from_mapping(_with_objects({}, objects or {}), env)

    @classmethod
    def _parse(cls, data: dict[str, object]) -> Self:
        database = _section(data, "database")
        prefix = _text(database, "prefix", "database")
        counters = _section(data, "counters")
        panel = _section(data, "panel")
        sessions = _section(panel, "sessions")

        return cls(
            database=DatabaseConfig(
                driver=_text(database, "driver", "database"),
                path=_path(database, "path", "database"),
                connection=_object(database, "connection"),
                prefix="shieldon_" if prefix is None else prefix,
            ),
            counters=CountersConfig(
                driver=_text(counters, "driver", "counters"),
                cache=_cache(counters, "counters"),
            ),
            panel=PanelConfig(
                secret_key=_text(panel, "secret_key", "panel"),
                path=_text(panel, "path", "panel") or "/shieldon",
                session_minutes=_int(panel, "session_minutes", "panel", 30),
                secure_cookie=_bool(panel, "secure_cookie", "panel", default=True),
                cookie_name=_text(panel, "cookie_name", "panel") or "shieldon_session",
                app_name=_text(panel, "app_name", "panel") or "Shieldon",
                locale=_text(panel, "locale", "panel") or PanelLocale.ENGLISH,
                logo_url=_text(panel, "logo_url", "panel"),
                sessions=SessionsConfig(
                    driver=_text(sessions, "driver", "panel.sessions"),
                    cache=_cache(sessions, "panel.sessions"),
                ),
            ),
        )


def parse_json(text: str | bytes) -> dict[str, object]:
    """The JSON object of a configuration, unchecked; ConfigError for any other JSON."""
    try:
        data = json.loads(text)
    except ValueError as error:
        msg = f"The configuration is not JSON: {error}"
        raise ConfigError(msg, "") from error

    if not isinstance(data, dict):
        raise ConfigError("The configuration must be a JSON object.", "")

    return data


def read_file(path: str | os.PathLike[str]) -> dict[str, object]:
    """The JSON object of a configuration file, unchecked, as ``parse_json()``."""
    try:
        # The operator names this file (--config): any path they can read is meant.
        text = Path(path).read_bytes()  # NOSONAR(S8707)
    except OSError as error:
        msg = f"Cannot read the configuration {os.fspath(path)}: {error.strerror}"
        raise ConfigError(msg, "") from error

    return parse_json(text)


def _enum[E: (DatabaseDriver, StoreDriver, PanelLocale)](
    kind: type[E], value: object, key: str
) -> E:
    try:
        return kind(str(value))
    except ValueError:
        names = ", ".join(member.value for member in kind)
        given = str(value)
        # A connection string put in the wrong place keeps its credentials out of the error.
        shown = "a connection string" if "://" in given or "@" in given else f'"{given}"'
        msg = f"{key} must be one of {names}; {shown} given."
        raise ConfigError(msg, key) from None


def _store(driver: StoreDriver | str | None, cache: Cache | None, key: str) -> StoreDriver | None:
    resolved = (
        None if driver is None or driver == "" else _enum(StoreDriver, driver, f"{key}.driver")
    )

    if resolved is StoreDriver.CACHE and cache is None:
        msg = f"{key}.cache is required for driver cache: a Cache of the application's."
        raise ConfigError(msg, f"{key}.cache")

    if resolved is not StoreDriver.CACHE and cache is not None:
        msg = f'{key}.cache is only used by driver cache; set {key}.driver to "cache".'
        raise ConfigError(msg, f"{key}.cache")

    return resolved


def _environment(
    env: Mapping[str, str], config: Mapping[str, object]
) -> tuple[dict[str, object], dict[str, str]]:
    """The keys the environment sets, nested, and the variable of each.

    Leaves out the environment's ``database.driver`` and ``database.path``
    where the configuration's database is another (``ShieldonConfig``).
    """
    data: dict[str, object] = {}
    sources: dict[str, str] = {}
    skipped = _overridden(config)

    for key, variable in ENVIRONMENT.items():
        value = env.get(variable, "")
        if value != "" and key not in skipped:
            _put(data, key, value)
            sources[key] = variable

    return data, sources


def _overridden(config: Mapping[str, object]) -> frozenset[str]:
    database = config.get("database")
    if not isinstance(database, Mapping):
        return frozenset()

    skipped: set[str] = set()
    if database.get("path") not in (None, ""):
        skipped.add("database.driver")

    driver = database.get("driver")
    if database.get("connection") is not None or driver not in (None, "", "sqlite"):
        skipped.add("database.path")

    return frozenset(skipped)


def _source_note(key: str, sources: Mapping[str, str]) -> str | None:
    """Where the environment gave ``key``, or the driver its error is about; None for neither."""
    notes = [f"from {sources[key]}"] if key in sources else []
    section, _, name = key.rpartition(".")
    driver = f"{section}.driver"

    # The keys a driver asks for, or refuses.
    if name in {"path", "connection", "cache"} and driver in sources:
        notes.append(f"{driver} from {sources[driver]}")

    return "; ".join(notes) or None


def _overlay(target: dict[str, object], data: Mapping[str, object], section: str) -> None:
    """Lay ``data`` over ``target``, section by section; ConfigError for an unknown key."""
    allowed = _SECTIONS[section]

    for name, value in data.items():
        key = f"{section}.{name}" if section else str(name)

        if name not in allowed:
            msg = f"{key} is not a configuration key; {section or 'the top level'} takes " + (
                ", ".join(sorted(allowed)) + "."
            )
            raise ConfigError(msg, key)

        if key not in _SECTIONS:
            target[name] = value
            continue

        if not isinstance(value, Mapping):
            msg = f"{key} must be a mapping of keys to values."
            raise ConfigError(msg, key)

        inner = target.get(name)
        nested: dict[str, object] = inner if isinstance(inner, dict) else {}
        target[name] = nested
        _overlay(nested, value, key)


def _with_objects(data: dict[str, object], objects: Mapping[str, object]) -> dict[str, object]:
    for key, value in objects.items():
        if key not in OBJECT_KEYS:
            msg = f"objects takes {', '.join(OBJECT_KEYS)}; {key} given."
            raise ConfigError(msg, key)

        _put(data, key, value)

    return data


def _put(data: dict[str, object], key: str, value: object) -> None:
    *sections, name = key.split(".")
    target = data

    for section in sections:
        inner = target.get(section)
        target[section] = inner = inner if isinstance(inner, dict) else {}
        target = inner

    target[name] = value


def _section(data: dict[str, object], name: str) -> dict[str, object]:
    section = data.get(name)

    return section if isinstance(section, dict) else {}


def _text(section: dict[str, object], name: str, at: str) -> str | None:
    value = section.get(name)

    if value is None or isinstance(value, str):
        return value

    msg = f"{at}.{name} must be a string."
    raise ConfigError(msg, f"{at}.{name}")


def _path(section: dict[str, object], name: str, at: str) -> str | None:
    value = section.get(name)

    if isinstance(value, os.PathLike):
        return os.fspath(value)  # type: ignore[no-any-return]

    return _text(section, name, at)


def _int(section: dict[str, object], name: str, at: str, default: int) -> int:
    value = section.get(name, default)

    if isinstance(value, str) and value.strip().isdecimal():
        return int(value)

    if isinstance(value, int) and not isinstance(value, bool):
        return value

    msg = f"{at}.{name} must be a whole number."
    raise ConfigError(msg, f"{at}.{name}")


def _bool(section: dict[str, object], name: str, at: str, *, default: bool) -> bool:
    value = section.get(name, default)

    if isinstance(value, bool):
        return value

    msg = f"{at}.{name} must be true or false."
    raise ConfigError(msg, f"{at}.{name}")


def _object(section: dict[str, object], name: str) -> ConnectionSource | None:
    value = section.get(name)

    if value is None or callable(value) or hasattr(value, "cursor"):
        return value  # type: ignore[return-value]

    msg = "database.connection must be a DB-API 2.0 connection or a function that opens one."
    raise ConfigError(msg, "database.connection")


def _cache(section: dict[str, object], at: str) -> Cache | None:
    value = section.get("cache")

    if value is None or all(callable(getattr(value, method, None)) for method in _CACHE_METHODS):
        return value  # type: ignore[return-value]

    msg = f"{at}.cache must be a Cache: an object with get, set, delete and has."
    raise ConfigError(msg, f"{at}.cache")


_CACHE_METHODS: Final = ("get", "set", "delete", "has")
