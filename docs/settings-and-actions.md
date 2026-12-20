# Settings and actions

[All documentation](README.md)

What an administrator does (ban an address, lift a ban, change a limit)
is an *action*: a small class you build once with its stores and call
with the request's values. The actions dispatch an event for each change,
so alerts and logs follow. Settings edited at run time are stored and
layered over your static configuration.

## Bans and allows

```python
from shieldon.actions.allow_ip import AllowIp
from shieldon.actions.ban_ip import BanIp
from shieldon.actions.reset_counters import ResetCounters
from shieldon.actions.revoke_allow import RevokeAllow
from shieldon.actions.unban_ip import UnbanIp

BanIp(rules, clock, events)("203.0.113.7")  # for good
BanIp(rules, clock, events)("203.0.113.7", 86400)  # for a day
UnbanIp(rules, events)("203.0.113.7")  # the lifted ban, or None
AllowIp(rules, clock, events)("198.51.100.7")  # skips every later stage
RevokeAllow(rules, events)("198.51.100.7")  # the revoked allow, or None
ResetCounters(pipeline, events)("192.0.2.10")  # the filters start counting over
```

- A ban replaces any rule the address had, an allow included, and the
  other way round. `UnbanIp` leaves an allow alone and `RevokeAllow` a
  ban.
- Each raises `ValueError` for an address that is not valid, or a
  duration outside one second to a hundred years (leave it out for good).
- A manual ban is refused, not challenged: a CAPTCHA cannot lift it.
  After `UnbanIp` the filters may still challenge the address for what
  they counted; `ResetCounters` starts those counts over.

## The clean-up

Schedule it on one server, never on the request path:

```python
from shieldon.actions.prune_expired import PruneExpired
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

pruned = PruneExpired(rules, SqlLogRepository(db), clock, events)(log_days=30)
print(pruned.rules, pruned.logs)  # what was deleted
counters.prune()  # SqlCounterStore: expired counters
```

`log_days=None` keeps every log entry; otherwise it is 1 to 36,500.

## Run-time settings

`SettingsSchema.defaults()` lists the settings that may change at run time
(stored in a `SettingsRepository`, such as `SqlSettingsRepository`), and
what each accepts. Their keys follow the PHP package's configuration
(`filters.frequency.per_minute`, `rules.ip.deny`, `bans.temporary_seconds`,
`edge.never_block`, ...). Anything that names a class, a connection or a
file stays static on purpose: a setting must never load code.

`Settings.resolve()` gives the settings in force: your static
configuration (nested dicts) with the stored values over it, each typed
and checked. Strings from the environment are read as their type ("60"
as 60, "false" as False); a value that does not fit raises
`InvalidSetting` (a `ValueError` whose `key` names the setting) rather
than being skipped, so a typo never weakens the firewall unnoticed.

```python
from shieldon.settings.settings import Settings
from shieldon.settings.settings_schema import SettingsSchema
from shieldon.storage.sql.sql_settings_repository import SqlSettingsRepository

schema = SettingsSchema.defaults()
store = SqlSettingsRepository(db)
static = {"filters": {"frequency": {"per_second": 5, "per_minute": 60}}}

settings = Settings.resolve(static, store.all(), schema)
per_minute = settings.nullable_integer("filters.frequency.per_minute")
```

Build your stages from the settings in force, so a change made at run
time applies from the next request on (cache the resolved settings, and
drop the cache on the `SettingsUpdated` event), as below.

### Applying changes without a restart

The middleware takes a function in place of the `Guard`, and calls it
once per request (the ASGI one in a worker thread). Build the Guard from
the settings in force there, keep it, and drop it when the settings
change. `SettingsUpdated` is dispatched only in the process that made the
change, so a time limit makes the other workers follow:

```python
import threading
import time

from shieldon.actions.update_settings import UpdateSettings
from shieldon.dispatch.event_dispatcher import EventDispatcher
from shieldon.events.settings_updated import SettingsUpdated
from shieldon.middleware import AsgiMiddleware, Guard
from shieldon.settings.settings import Settings


class CurrentGuard:
    """The Guard built from the settings in force, built again when they change."""

    def __init__(self, seconds: float = 30.0) -> None:
        self._seconds = seconds
        self._lock = threading.Lock()
        self._guard: Guard | None = None
        self._built = 0.0

    def __call__(self) -> Guard:
        with self._lock:
            if self._guard is None or time.monotonic() - self._built > self._seconds:
                settings = Settings.resolve(static, store.all(), schema)
                self._guard = build_guard(settings)  # your stages and Guard, from the settings
                self._built = time.monotonic()

            return self._guard

    def forget(self, event: SettingsUpdated) -> None:
        with self._lock:
            self._guard = None


current_guard = CurrentGuard()
events = EventDispatcher({SettingsUpdated: [current_guard.forget]})
update = UpdateSettings(store, schema, static, events)

app = AsgiMiddleware(app, current_guard)  # or WsgiMiddleware
```

Keep the stores (the database connection, the counter store) out of
`build_guard()` and share them: only the stages and their limits need
building again.

`UpdateSettings` changes them. Only keys of the schema are accepted, each
typed, and the result is resolved over the static configuration before
anything is written, so a value that would break the next request is
refused here:

```python
from shieldon.actions.update_settings import UpdateSettings

update = UpdateSettings(store, schema, static, events)

update({"filters.frequency.per_minute": "30", "rules.ip.deny": ["192.0.2.0/24"]})
update({}, forget=["filters.frequency.per_minute"])  # the static value applies again
```

- `check=` is called with the settings that would be in force and the
  keys changed, before anything is written; raise `ValueError` to refuse
  them (a CAPTCHA driver whose keys you do not have, say).
- Add settings of your own with
  `schema.with_settings(Setting("app.max_items", SettingType.INT, min=1, max=10))`.
- `KeepOffEdge(update)(["198.51.100.7"])` adds addresses to
  `edge.never_block`, so the next edge sync takes them off every
  provider while the firewall still bans them.
- `ArrangePipeline(update)(layout, order, disabled)` stores a new order of
  the stages, checked by `OrderJudge` first: an order with an error raises
  `PipelineRefused` and nothing is stored.

### Credentials

The edge providers' credentials (`edge.providers.cloudflare.api_token`,
...) may be stored too, so an edge can be set up without a deploy. They
are stored sealed, never in clear: give `UpdateSettings` a `SecretBox`,
an object with `seal(secret) -> str` and `open(sealed) -> str` over your
own authenticated encryption, or it refuses them. The standard library
has no authenticated encryption, so Shieldon ships no `SecretBox`: write
one in your application over a library you trust, such as
[cryptography](https://cryptography.io/)'s `Fernet` or `AESGCM`, with
the key kept out of the database. `settings.secret(key,
box)` opens one again and returns a `Secret`, whose `repr()` never shows
the value; a stored secret that cannot be opened (the key changed, or it
was altered) raises `UnreadableSecret`, naming the setting and never the
value.

## See also

- [How it works](how-it-works.md#bans).
- [Without a framework](without-a-framework.md).
