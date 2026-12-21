# Configuration

[All documentation](README.md)

Shieldon for Python is configured in code: you build the stages with
their options and hand them to the `Firewall`. Some options can also be
changed at run time, stored in the database and layered over your static
configuration. This page lists every stage's options and defaults, the
run-time settings and how to apply them without a restart, and the pages
visitors see.

## The stages

Every option is a constructor argument. The table lists what each stage
needs and its options with their defaults:

| Stage | Needs | Options (defaults) |
|---|---|---|
| `IpRule` | | `allow=()`, `deny=()`, `deny_all=False`. Addresses and CIDR ranges, IPv4 and IPv6. |
| `RuleListRule` | rule repository, clock | `escalation=None`: an `Escalation(attempts=10, within=5, reset_after=1800)` turns repeated temporary bans permanent. |
| `TrustedBotRule` | resolver, counter store, clock | `bots=None` (`TrustedBot.defaults()`: Google, Bing, Yahoo, Yandex, Facebook, Twitter), `deny_impostors=True`, `lookups_per_client=10` and `lookups_total=100` (a minute; `None` for no global limit), `remember_verified=3600`, `remember_impostors=300`, `ipv6_prefix=64`. |
| `HoneypotRule` | trap file or trap set | `ban_seconds=86400` (`None` for good), `crawlers=()`, `ban_cross_site=False`. See [Honeypot](honeypot.md). |
| `ProbeRule` | probe catalogue | `ban_seconds=86400`, `ban_after=3`, `ban_window=600`, `crawlers=()`, `ban_cross_site=False`, `routes=None`. See [Scanner probes](scanner-probes.md). |
| `UserAgentRule` | | `deny=()` (plain-text fragments, case-insensitive), `deny_empty=False`. |
| `HeaderRule` | | `deny=None` (a header name mapped to fragments), `require=()` (headers that must be sent, such as `Accept-Language`). |
| `RdnsRule` | resolver | `deny=()` (domains), `require_hostname=False`, `require_forward_match=False`. With no option set it looks nothing up. |
| `FrequencyFilter` | counter store, clock | `per_second`, `per_minute`, `per_hour`, `per_day`, each `None` (off) by default; `ipv6_prefix=64`. |
| `CookieFilter` | counter store, clock | `name="ssjd"`, `value="1"`, `limit=5`, `window=3600`, `ipv6_prefix=64`. See [The JavaScript cookie](javascript-cookie.md). |
| `RefererFilter` | counter store, clock | `limit=10`, `window=3600`, `ipv6_prefix=64`. |
| `MultiSessionFilter` | counter store | `limit=5`, `window=3600`, `ipv6_prefix=64`. |
| `SessionLimitFilter` | counter store | `limit=1000` visitors online, `period=300` seconds after their last request, `ipv6_prefix=64`. |

And what the `Firewall` takes besides the pipeline:

| Argument | What it does |
|---|---|
| `events` | An event dispatcher, for logs and [alerts](alerts.md). `EventDispatcher` is a minimal one. |
| `temporary_bans` | `TemporaryBans(rules, clock, seconds=3600)`: ban a challenged visitor until they solve the CAPTCHA. See [Bans](how-it-works.md#bans). |
| `requested_bans` | `RequestedBans(rules, clock, counters=None, ipv6_prefix=64)`: store the bans the honeypot, the scanner probes and your own stages ask for. Without `counters` it bans at the first request instead of waiting for `ban_after`. |
| `clock` | The clock for the events' times; `SystemClock` by default. |

The whole pipeline, in the order Shieldon's stages make sense in, with
the PHP package's default limits:

```python
from shieldon.dns.system_resolver import SystemResolver
from shieldon.honeypot.trap_file import TrapFile
from shieldon.inspection.filters.cookie_filter import CookieFilter
from shieldon.inspection.filters.multi_session_filter import MultiSessionFilter
from shieldon.inspection.filters.referer_filter import RefererFilter
from shieldon.inspection.filters.session_limit_filter import SessionLimitFilter
from shieldon.inspection.rules.header_rule import HeaderRule
from shieldon.inspection.rules.honeypot_rule import HoneypotRule
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.inspection.rules.trusted_bot_rule import TrustedBotRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.rules.requested_bans import RequestedBans

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),
        RuleListRule(rules, clock),
        TrustedBotRule(SystemResolver(), counters, clock),
        HoneypotRule(TrapFile("/var/lib/myapp/shieldon-honeypot.json")),
        ProbeRule(ProbeCatalogue(DefaultCatalogue.groups())),
        UserAgentRule(deny=["Ahrefs", "MJ12bot", "SemrushBot", "DotBot"]),
        HeaderRule(require=["Accept"]),
        FrequencyFilter(counters, clock, per_second=5, per_minute=60, per_hour=1000, per_day=5000),
        CookieFilter(counters, clock),
        RefererFilter(counters, clock),
        MultiSessionFilter(counters),
        SessionLimitFilter(counters, limit=1000),
    ]
)
firewall = Firewall(
    pipeline,
    temporary_bans=TemporaryBans(rules, clock, seconds=3600),
    requested_bans=RequestedBans(rules, clock, counters),
)
```

Leave out the stages you do not want: a stage that is not in the list
costs nothing. Each constructor checks its options and raises
`ValueError` (or `TypeError`) for one that does not fit, so a typo stops
the process at start-up instead of quietly weakening the firewall.

## Run-time settings

`SettingsSchema.defaults()` lists the settings that may change at run
time, and what each accepts. Their keys follow the PHP package's
configuration:

| Keys | What they hold |
|---|---|
| `rules.ip.allow`, `rules.ip.deny`, `rules.ip.deny_all` | The IP rule's lists. |
| `rules.user_agent.*`, `rules.header.require`, `rules.rdns.*`, `rules.trusted_bots.deny_impostors` | The other rules' options. |
| `filters.frequency.per_second` ... `per_day`, `filters.cookie.*`, `filters.referer.*`, `filters.multi_session.*`, `filters.session_limit.*` | The filters' limits and windows. |
| `bans.temporary_seconds`, `bans.escalation.*` | The temporary ban's length and the escalation. |
| `honeypot.*`, `probes.*` | The honeypot's and the scanner probes' bans, groups, patterns and exceptions. |
| `captcha.driver`, `pages.show_reason`, `pages.contact_url`, `logs.retention_days`, `notifications.events` | The CAPTCHA driver's name, the pages' options, the log retention and the alerts' events. |
| `pipeline.order`, `pipeline.enabled`, `pipeline.disabled` | The order of the stages and their switches; see [Rule components](rule-components.md). |
| `edge.*` | The [edge firewalls](edge-firewalls.md), their credentials included. |

Shieldon stores and checks these values; your code reads them when it
builds the stages (below), so a key you never read changes nothing.
Anything that names a class, a connection or a file stays static on
purpose: a setting must never load code. The stored values live in a
`SettingsRepository`, such as `SqlSettingsRepository`.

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
time applies from the next request on, as below.

### Changing a setting

`UpdateSettings` changes them. Only keys of the schema are accepted, each
typed, and the result is resolved over the static configuration before
anything is written, so a value that would break the next request is
refused here:

```python
from shieldon.actions.update_settings import UpdateSettings

update = UpdateSettings(store, schema, static)

update({"filters.frequency.per_minute": "30", "rules.ip.deny": ["192.0.2.0/24"]})
update({}, forget=["filters.frequency.per_minute"])  # the static value applies again
```

- `check=` is called with the settings that would be in force and the
  keys changed, before anything is written; raise `ValueError` to refuse
  them (a CAPTCHA driver whose keys you do not have, say).
- Give it an event dispatcher (`events=`) and it dispatches
  `SettingsUpdated` after each change.
- Add settings of your own with `schema.with_settings(...)`; see
  [Extending](extending.md#your-own-settings).

### Applying changes without a restart

The middleware takes a function in place of the `Guard`, and calls it
once per request (the ASGI one in a worker thread). Build the Guard from
the settings in force there, keep it, and drop it when the settings
change. `SettingsUpdated` is dispatched only in the process that made the
change, so a time limit makes the other workers follow:

```python
import threading
import time

from shieldon.dispatch.event_dispatcher import EventDispatcher
from shieldon.events.settings_updated import SettingsUpdated
from shieldon.middleware import AsgiMiddleware, Guard


def build_guard(settings: Settings) -> Guard:
    """Your stages and Guard, from the settings in force."""
    pipeline = InspectionPipeline(
        [
            IpRule(allow=settings.strings("rules.ip.allow"), deny=settings.strings("rules.ip.deny")),
            RuleListRule(rules, clock),
            FrequencyFilter(
                counters,
                clock,
                per_second=settings.nullable_integer("filters.frequency.per_second"),
                per_minute=settings.nullable_integer("filters.frequency.per_minute"),
            ),
        ]
    )
    firewall = Firewall(pipeline, temporary_bans=TemporaryBans(rules, clock))
    captcha = ImageCaptcha(config.CAPTCHA_SECRET, counters, clock)

    return Guard(firewall, captcha=captcha, resolve=ResolveChallenge(rules, pipeline))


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
                self._guard = build_guard(Settings.resolve(static, store.all(), schema))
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

### Credentials

The edge providers' credentials (`edge.providers.cloudflare.api_token`,
...) may be stored too, so an edge can be set up without a deploy. They
are stored sealed, never in clear: give `UpdateSettings` a `SecretBox`
(`secrets=`), an object with `seal(secret) -> str` and
`open(sealed) -> str` over your own authenticated encryption, or it
refuses them. The standard library has no authenticated encryption, so
Shieldon ships no `SecretBox`: write one in your application over a
library you trust, such as [cryptography](https://cryptography.io/)'s
`Fernet` or `AESGCM`, with the key kept out of the database.
`settings.secret(key, box)` opens one again and returns a `Secret`, whose
`repr()` never shows the value; a stored secret that cannot be opened
(the key changed, or it was altered) raises `UnreadableSecret`, naming
the setting and never the value.

## The pages visitors see

`Guard` draws the block page (403 or 503) and the challenge page (403,
or 422 after a wrong answer) with `DefaultPages`: plain English pages
with no outside resources. Two arguments change them:

- `pages`: an object with `blocked(verdict)` and
  `challenge(form, styles, options)`, each returning a whole HTML
  document, to draw the pages in your site's style and language.
  `styles` is the CAPTCHA's stylesheet (the slider has one) for a
  `<style>` in the `<head>`, with `options.nonce`.
  `DefaultPages(show_reason=True)` adds the reason code, such as
  `minutely_limit`, to the block page.
- `form_options`: a function of the visitor and whether their last answer
  failed, returning the CAPTCHA's `FormOptions`: the language
  (`FormOptions("zh-TW")`), the texts by driver (`"image.label"`,
  `"pow.working"`, `"noscript"`, ...) and your Content-Security-Policy
  nonce, which the drivers put on their `<script>` and `<style>`.

```python
from shieldon.captcha.form_options import FormOptions
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.middleware.pages import DefaultPages


class SitePages:
    def blocked(self, verdict: Verdict) -> str:
        return "<!doctype html><title>Blocked</title><p>Your request was blocked.</p>"

    def challenge(self, form: str, styles: str | None, options: FormOptions) -> str:
        nonce = f' nonce="{options.nonce}"' if options.nonce else ""
        style = f"<style{nonce}>{styles}</style>" if styles else ""
        return f"<!doctype html><title>Check</title>{style}<h1>One moment</h1>{form}"


def form_options(visitor: Visitor, retry: bool) -> FormOptions:
    language = "zh-TW" if (visitor.header("Accept-Language") or "").startswith("zh") else "en"
    return FormOptions(language, nonce=None, retry=retry)


guard = Guard(firewall, captcha=captcha, resolve=resolve, pages=SitePages(), form_options=form_options)
debug_guard = Guard(firewall, captcha=captcha, resolve=resolve, pages=DefaultPages(show_reason=True))
```

## See also

- [Installation](installation.md).
- [Bans, allows and the clean-up](actions.md): the actions that change
  rules and settings.
- [Extending](extending.md#your-own-settings): settings of your own.
