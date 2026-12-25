# Porting Shieldon 3.x Core to Python

This repository ports **Shieldon 3.x Core** (`src/Core` of
[terrylinooo/shieldon](https://github.com/terrylinooo/shieldon), branch `3.x`)
to Python. The PHP code is the source of truth: same detection semantics,
defaults, thresholds, ordering, error conditions, data formats and stored
schema. The Laravel integration (`src/Laravel`) is out of scope.

The design is idiomatic Python, not a line-by-line transliteration. Every
intentional difference from PHP is recorded under
[Deviations from PHP](#deviations-from-php).

## Gates

`scripts/check.sh` is the only gate, locked before any feature code (as the
PHP project did in its second commit). It runs, and fails on the first
failure:

| Gate | PHP | Python |
| --- | --- | --- |
| Format | `pint --test` | `ruff format --check` |
| Lint | Pint rules | `ruff check` (pycodestyle, pyflakes, isort, bugbear, bandit, pylint, ...) |
| Types | PHPStan level 8 | `mypy --strict` over `src` and `tests` |
| Architecture | `tests/ArchTest.php` (Pest arch) | `tests/test_architecture.py` (`ast`, never imports the code) |
| Tests + coverage | Pest `--coverage --min=100` | pytest + pytest-cov, line coverage `fail_under = 100` |

CI (`.github/workflows/ci.yml`) runs `scripts/check.sh` on Python 3.12, 3.13
and 3.14. Locally: `UV_PYTHON=3.12 scripts/check.sh`.

No `# pragma: no cover` except for a genuinely unreachable platform branch,
written as `# pragma: no cover -- platform: <reason>` on that line;
`tests/test_architecture.py` rejects any other form (it reads them with
coverage.py's own pattern, so "# pragma no cover" without the colon is
caught too), and `pyproject.toml` sets no coverage exclusion patterns of its
own. coverage.py 7 still applies its two other defaults: a body that is only
`...` (the `Protocol` methods in `shieldon.contracts`, which have nothing to
run) and an `if TYPE_CHECKING:` block, which `src` does not use. Coverage also reports namespace
packages (`include_namespace_packages`), and the architecture test requires
an `__init__.py` in every package, so a forgotten `__init__.py` cannot hide
untested code.

`tests/test_porting.py` checks this file: the checklist lists exactly the PHP
files of the snapshot `tests/data/php_core_deps.json`, every file's stage is
at or after the stage of every file it depends on, a `done` file depends only
on `done` files and its Python target exists. The snapshot is written by
`scripts/php_deps.py` from the PHP repository; when the PHP source is next to
this one (`../shieldon`, or `SHIELDON_PHP_SOURCE`), the test also checks the
snapshot is current.

## Releasing

`.github/workflows/release.yml` publishes to PyPI by trusted publishing (no
token) when a version tag is pushed. PyPI must trust it first: project
`shieldon`, owner `terrylinooo`, repository `shieldon.py`, workflow
`release.yml`, environment `pypi`. For each release:

1. Set the version in `pyproject.toml` and `Firewall.VERSION`, and give its
   entry in `CHANGELOG.md` the day's date instead of "Unreleased".
2. Commit, push, and wait for CI.
3. `git tag v1.0.0 && git push origin v1.0.0`.

The workflow runs CI's gates again, refuses a tag that is not the version or
has no dated changelog entry, and publishes the wheel and the sdist. PyPI
never takes the same version twice.

## Conventions

### Naming and layout

| PHP | Python |
| --- | --- |
| `Shieldon\Core\Net\IpAddress` (`src/Core/Net/IpAddress.php`) | `shieldon.net.ip_address.IpAddress` (`src/shieldon/net/ip_address.py`) |
| Namespace folder `PascalCase` | package `snake_case` (`Storage/Pdo` -> `storage/sql`, `Storage/SimpleCache` -> `storage/cache`) |
| Class `PascalCase` | class `PascalCase` |
| Method / function `camelCase` | `snake_case` |
| Class constant `UPPER_CASE` | module or class constant `UPPER_CASE` (`typing.Final`) |
| `enum Foo: string` in `Enums/` | `class Foo(StrEnum)` in `src/shieldon/enums/` (int-backed: `IntEnum`; pure: `Enum`) |
| `final class` | plain class; `@typing.final` where the PHP arch test asserts `final` |
| `final readonly class` value object / event | `@dataclass(frozen=True, slots=True)` |
| Invokable action (`__invoke`) | class with `__call__` |
| Named constructors (`Foo::fromArray()`) | `@classmethod` (`Foo.from_dict()`) |
| `array<string, mixed>` shapes | `TypedDict` or a frozen dataclass; lists as `list` / `tuple` |
| `?T` | `T \| None` |
| `declare(strict_types=1)` | `mypy --strict`; no runtime coercion |
| Static-only class (`IpAddress::pack()`) | class with `@staticmethod`s, so call sites read alike (`IpAddress.pack()`) |
| Enum case `Reason::IpAllowed` | member `Reason.IP_ALLOWED` (value unchanged: `"ip_allowed"`) |
| `IpSet::from()` (`from` is a keyword) | `IpSet.of()`; likewise `Fragments::from()` -> `Fragments.of()` |
| `BanRequest::for()` (`for` is a keyword) | `BanRequest.for_seconds()` |
| `Verdict::undecided()` (clashes with the `undecided` field) | `Verdict.undecided_allow()` |
| `SettingsSchema::with()` (`with` is a keyword) | `SettingsSchema.with_settings()` |
| `Settings::bool()`, `int()`, `nullableInt()` (as method names they would shadow the built-in types in the class body's annotations) | `Settings.boolean()`, `integer()`, `nullable_integer()`; `strings()` keeps its name |
| `Paging::assert()` (`assert` is a keyword) | `Paging.check()` |
| `EdgeSet::with()` (`with` is a keyword) | `EdgeSet.with_changes()` |
| `DesiredBlocklist::for()` (`for` is a keyword) | `DesiredBlocklist.for_edge()` |
| `Suppressed::$from` (`from` is a keyword) | `Suppressed.from_` |
| `SettingValues::assertKey()`, `EdgeStateValues::assertName()` | `SettingValues.check_key()`, `EdgeStateValues.check_name()` (as `Paging.check()`) |
| `Truncate::to($text, $max)` | `Truncate.to(text, limit)` (`max` is a builtin) |
| `Storage/Pdo/Pdo*` (`PdoCounterStore`, `PdoSchema`, ...), `SimpleCacheCounterStore` | `storage/sql/Sql*` (`SqlCounterStore`, `SqlSchema`, ...), `storage/cache/CacheCounterStore`; `RuleSql` and `Database` keep their names |
| `InvalidProbePattern::inExceptions()` (clashes with the `in_exceptions` field) | `InvalidProbePattern.as_exception_error()` |
| `ProbePattern::parse()` (private constructor) | `ProbePattern.parse()`, and `ProbePattern(pattern)` runs the same checks |
| static `DescribedStage::describe()` | `@classmethod describe()` |
| `toArray()` returning a list | `to_list()` |
| `toArray()` / `toSettings()` returning an array shape (`Component`, `Condition`, `PipelineLayout`) | `to_dict()` / `to_settings()` returning a `TypedDict` (`ComponentData`, `ConditionData`, `LayoutSettings`, `Overrides`); `PipelineTrial::run()` returns a `TrialResult` |
| `PipelineEntry::$class` (`class` is a keyword) | `PipelineEntry.stage_class` |
| `Firewall::inspectWith()` | `Firewall.inspect_with()` |
| Pest test `it('bans the ip')` | `def test_bans_the_ip()` in `tests/<package>/test_<module>.py` |
| `tests/Core/Fakes/*` | `tests/fakes/*` |
| `tests/Contracts/*Contract.php` (shared repository contracts) | `tests/contracts/*_contract.py` (reusable test functions run against every store) |
| `private function __construct()` on a value object | a constructor that runs the named constructor's checks (see Deviations) |

Import paths: every class is imported from its module
(`from shieldon.net.ip_set import IpSet`), one module per PHP file, and the
subpackages' `__init__.py` files re-export nothing. Decided in stage 8,
with the whole public surface known: the module paths are the public API.
Package-level re-exports would make importing any one class load its
whole package (the SQL stores, the edge drivers, the PNG coder) and invite
import cycles between packages that use each other's modules
(`settings` and `actions`). The exceptions are the two integration entry
points: `shieldon.middleware`, whose `__init__.py` re-exports `Guard`,
`GuardResponse`, `Pages`, `DefaultPages`, `WsgiMiddleware` and
`AsgiMiddleware` with `__all__`, `shieldon.panel` (the admin panel),
which re-exports `Panel`, `PanelOptions`, `PanelRequest`, `PanelResponse`,
`AsgiPanel` and `WsgiPanel`, and `shieldon.config` (the configuration),
which re-exports `ShieldonConfig`, its sections (`DatabaseConfig`,
`CountersConfig`, `PanelConfig`, `SessionsConfig`), `build`, `Setup` and
`ConfigError` (their modules stay importable too).

### Errors and exceptions

| PHP | Python |
| --- | --- |
| `final class X extends InvalidArgumentException` | `class X(ValueError)` |
| `final class X extends RuntimeException` | `class X(RuntimeError)` |
| `\InvalidArgumentException` thrown directly | `ValueError` |
| `\TypeError` / `\ValueError` from PHP itself | `TypeError` / `ValueError` |
| `\JsonException` | `ValueError` (`json.JSONDecodeError` is a subclass) |
| `\PDOException` | the DB-API driver's own `Error` subclass (`sqlite3.Error`, ...), not wrapped |
| PSR-16 `InvalidArgumentException` | `ValueError` |
| PSR-18 `ClientExceptionInterface` (`Psr18FormPoster` treats any as "no answer") | `shieldon.http_client.errors.HttpClientError`, the base class every `HttpClient` raises |
| PSR-18 `NetworkExceptionInterface` (cause `network error` in `Psr18WebhookPoster` / `Psr18EdgeHttp`) | `http_client.errors.NetworkError(HttpClientError)`; the urllib client raises it for `urllib.error.URLError` (not `HTTPError`), `TimeoutError` and any other `OSError` |
| PSR-18 `RequestExceptionInterface` (cause `request refused by the HTTP client`) | `http_client.errors.RequestError(HttpClientError)`; the urllib client raises it when urllib rejects the request itself (`ValueError`: bad URL or scheme) |
| any other `Throwable` from the client (cause = short class name, empty for an anonymous class) | any other exception: cause = `type(e).__name__` |
| a non-2xx answer | not an exception, as in PSR-18: urllib's `HTTPError` is turned back into a response |

Messages keep the PHP wording so the behaviour is recognisable. No secret,
token, CAPTCHA answer or key ever appears in a message or log line.

### PSR interfaces -> local Protocols

The core depends only on `typing.Protocol`s in `shieldon.contracts`, so users
can inject their own implementations without subclassing.

| PHP | Python |
| --- | --- |
| `Psr\Clock\ClockInterface` / `Contracts\Clock` | `contracts.clock.Clock` (`now() -> datetime`); `clock.system_clock.SystemClock`, `clock.frozen_clock.FrozenClock` |
| `Psr\SimpleCache\CacheInterface` | `contracts.cache.Cache` (`get` / `set` / `delete` / `has` with TTL seconds); `storage.cache.cache_counter_store.CacheCounterStore` uses it |
| `Psr\EventDispatcher\EventDispatcherInterface` | `contracts.event_dispatcher.EventDispatcherInterface` (`dispatch(event) -> event`); the implementation keeps the PHP name, `dispatch.event_dispatcher.EventDispatcher` |
| `Psr\EventDispatcher\StoppableEventInterface` (checked in `Dispatch/EventDispatcher.php`) | `contracts.event_dispatcher.StoppableEventInterface` (`is_propagation_stopped() -> bool`), a `runtime_checkable` Protocol so the dispatcher can test for it as PHP's `instanceof` does |
| `Psr\Http\Client\ClientInterface` (+ PSR-17 request / stream factories) | `contracts.http_client.HttpClient` (`send(HttpRequest) -> HttpResponse`; the request and response are frozen dataclasses in `http_client.message`, so no PSR-17 factories); default `http_client.urllib_client.UrllibClient`. `Psr18FormPoster`, `Psr18WebhookPoster`, `Psr18EdgeHttp` become `UrllibFormPoster`, `UrllibWebhookPoster`, `UrllibEdgeHttp`, which take an `HttpClient` exactly as the PHP classes take a PSR-18 client |
| `Psr\Http\Message\ServerRequestInterface` (`VisitorFactory::fromServerRequest`) | `VisitorFactory.from_wsgi_environ()` / `from_asgi_scope()` (plain dicts, no framework types), and `from_request()` (a plain description of the request, for any other server; see the deviation table) |
| `Contracts\HostnameResolver` | `contracts.hostname_resolver.HostnameResolver`; `dns.system_resolver.SystemResolver` uses `socket` |
| `Contracts\*Repository`, `CounterStore`, `SecretBox`, ... | `contracts.<snake_name>.<SameName>` Protocols ("Store" family) with the same methods in `snake_case` |

A Protocol keeps its PHP name. It never shares its class name with an
implementation: where PSR and Core collide (`EventDispatcherInterface` vs
`Dispatch\EventDispatcher`) the Protocol keeps the PSR name, `...Interface`
included. src/Core uses no `Psr\Log`; nothing here logs.

### Types and platform services

| PHP | Python |
| --- | --- |
| `DateTimeImmutable` | timezone-aware `datetime.datetime` in **UTC**, truncated to whole seconds where PHP stores Unix timestamps (`Clock\Timestamp`); naive datetimes are rejected |
| `int` Unix timestamps in storage | `int` seconds (stored schema unchanged) |
| `PDO` (MySQL, PostgreSQL, SQLite) | a DB-API 2.0 (PEP 249) connection behind a small `Connection` Protocol. `sqlite3` is the bundled, tested driver; MySQL / PostgreSQL users pass their own DB-API connection (e.g. PyMySQL, psycopg) with the matching `Dialect`. Same table names, prefix (`shieldon_`), columns and indexes as `PdoSchema` |
| `ext-gd` (image CAPTCHA) | a pure-stdlib PNG encoder (`zlib` + `struct`) and a small raster drawer; no Pillow |
| `ext-openssl` (Google service account JWT, RS256) | stdlib-only RSA PKCS#1 v1.5 signing over the parsed PKCS#8 key (no `cryptography` dependency), decided in stage 7. Python's big-integer `pow()` is not constant-time, so the signer must use RSA blinding (a fresh `secrets` blinding factor per signature, CRT values checked) and the residual timing risk is recorded under deviations; if that cannot be made sound, stage 7 takes the access token from a user-supplied signer Protocol instead |
| `random_int`, `random_bytes`, `bin2hex(random_bytes())` | `secrets.randbelow`, `secrets.token_bytes`, `secrets.token_hex` (CSPRNG only; `random` is never used) |
| `hash_equals` | `hmac.compare_digest` |
| `hash_hmac`, `hash` | `hmac.new`, `hashlib` |
| `json_encode` / `json_decode` (`JSON_THROW_ON_ERROR`) | `json.dumps` / `json.loads`; encoding flags matched where the bytes are stored or signed (`separators=(",", ":")`, `ensure_ascii=False` for `JSON_UNESCAPED_UNICODE`, `/` escaping only where PHP escapes it) |
| `preg_match` (PCRE) | `re` (patterns reviewed for PCRE-only syntax) |
| `inet_pton` / IP math | `ipaddress` |
| `gethostbyaddr` / `gethostbynamel` | `socket.gethostbyaddr` / `socket.getaddrinfo` behind the Resolver Protocol |
| `mb_*` string functions | `str` (already Unicode); byte lengths via `.encode()` where PHP uses `strlen` on bytes |

### Sync / async policy

The core is synchronous, like PHP. I/O sits behind the small Protocols
above (Cache, Store, HttpClient, Resolver, Clock, EventDispatcher), so a user
can inject their own. Stage 8 adds ASGI and WSGI middleware in
`shieldon.middleware`, written against the bare protocols (no framework
dependency). The ASGI adapter calls the synchronous core through
`asyncio.to_thread` so it never blocks the event loop.

### Runtime dependencies

None. Standard library only (`zlib`/`struct` for PNG, `sqlite3`,
`urllib.request`, `socket`, `hmac`, `secrets`, `json`, `dataclasses`,
`enum`, `typing.Protocol`). `tests/test_architecture.py` fails on any
non-stdlib import, and on any web framework import, anywhere under
`src/shieldon`.

## Stage plan

Each stage ports its PHP files and **every** PHP test case under them (same
recognisable name), keeps coverage at 100% and ends with
`scripts/check.sh` green. Since every stage ends with `mypy --strict` green,
a file can only be ported in or after the stage of everything it uses. The
Stage column of the checklist is therefore computed from the PHP dependency
graph (`use` lines, same-namespace class names in code and docblock types,
the Pest contract functions, asset file names), not from the folder:

- each folder has a home stage (the table below);
- a source file that an earlier stage needs is pulled into that stage
  (`Rules/Rule.php` into stage 1 because `Edge/EdgeEntry.php` and
  `Events/IpBanned.php` use it, `Actions/BanIp.php` into stage 2 because
  `Inspection/BanRequest.php` uses its `MAX_SECONDS`, ...);
- a consumer whose dependencies land late moves later with its tests
  (`Rules/TemporaryBans.php` and `Rules/RequestedBans.php`, which `Firewall`
  uses and whose tests drive it, go to stage 3 with it; `Actions/ResolveChallenge.php` to stage 5;
  `Actions/SyncEdge.php` and `Actions/KeepOffEdge.php` to stage 7);
- a PHP test file lands in the first stage where everything it uses exists
  (`CoverageEdgesTest` and `ReleaseTest` stay in stage 8 on purpose).

A file pulled in before its PHP test gets interim Python tests for coverage
(allowed: "add tests as needed"); its PHP test cases arrive with the test
file's stage. `tests/test_porting.py` fails if any dependency points to a
later stage, so the column cannot drift from the graph.

| Stage | Scope | Home PHP folders | Pulled in from other folders |
| --- | --- | --- | --- |
| 0 | Gates: `scripts/check.sh`, CI, metadata, architecture test, porting test, this file | (none) | |
| 1 | Foundations: enums, IP addresses and ranges, hostnames, DNS resolvers, clock, event dispatcher, permissions, TOTP and recovery codes, logo branding, request path and proxy/edge ranges, `Visitor` and `VisitorFactory`, and every contract and event whose dependencies are here | `Enums`, `Net`, `Dns`, `Clock`, `Dispatch`, `Access`, `Auth`, `Branding`, `Http`, `Inspection/Visitor.php`, `Edge/EdgeSafety.php`; from `Contracts`: `Clock`, `CounterStore`, `FormPoster`, `HostnameResolver`, `SettingsRepository`, `AppRoutes`, `RuleRepository`; from `Events`: `AllowRevoked`, `BanEscalated`, `CaptchaPassed`, `CountersReset`, `ExpiredPruned`, `IpAllowed`, `IpBanned`, `IpUnbanned`, `SettingsUpdated` | `Rules/Rule`, `Edge/EdgeEntry`, `Edge/InvalidEdgeSetting` |
| 2 | Detection: the inspection pipeline, verdicts and ban requests, stage descriptions, the rules (IP, rule list with escalation, trusted bots, honeypot, probes, headers, user agents, reverse DNS) and the tripwire, the filters (frequency, referer, cookie, session limit, multiple sessions), the probe catalogue, honeypot traps; the request entry points (`Http`, `Visitor`, `VisitorFactory`) were done in stage 1 | `Inspection`, `Probes`, `Honeypot`, `Rules/Escalation.php`, the `Rules` tests of the stages (`RuleTest` completed with its `Escalation` case); `Http` and `VisitorTest` (done in stage 1) | `Actions/BanIp` (`BanRequest` uses its `MAX_SECONDS`), `Components/Glob` (`TrustedBot`), `Storage/InMemoryCounterStore`, `Pool`, `InMemoryRuleRepository`, `Paging` (the filter and rule tests run on them) |
| 3 | Components, pipeline and the Firewall: components built in the panel and their conditions, the component stage and the component store contract, the pipeline layout, order judge, built-in stage list and dry runs, the `Firewall` with its temporary and requested bans and its events | `Components`, `Pipeline`, `Firewall.php`, `Contracts/ComponentRepository.php`, `Events/VisitorBlocked.php` | `Rules/TemporaryBans`, `Rules/RequestedBans` (`Firewall` uses them; their tests drive it) |
| 4 | Rules, logs, settings, storage and actions: the log models, settings schema and values, the remaining store contracts, the other in-memory stores, SQL stores (sqlite3 + DB-API), cache counter store, shared store contract tests, ban escalation and unban / allow / revoke / reset / settings / pipeline actions, dashboard queries | `Rules` (but see stages 2 and 3), `Settings`, `Storage`, `Logs`, `tests/Contracts`, store contracts (`LogRepository`, `EdgeStateRepository`, `SecretBox`, `EdgeBlocklist`), `Actions`, `Queries` | `Actions/PruneExpired`; `Alerts/AlertThrottle`, `ThrottleDecision`, `Suppressed`, `InvalidAlertSetting` (`CounterStoreContract`); `Edge/DesiredBlocklist`, `DesiredSet`, `EdgeSet`, `EdgeSyncFailed`, `Alerts/Truncate` (`RuleRepositoryContract`, `EdgeBlocklist`); `Edge/EdgeSyncRecord`, `EdgeSyncResult`, `Alerts/Secret`; `StageDescriptionTest` (its settings check needs `SettingsSchema`) |
| 5 | Challenges: CAPTCHA interface and HTML, image CAPTCHA (stdlib PNG), slider, proof of work, reCAPTCHA v2/v3, Turnstile, HTTP client Protocol and urllib client, form poster, shipped JS/CSS as package data | `Captcha` | `Actions/ResolveChallenge` |
| 6 | Alerts: composer, deferred alerts, Slack / Discord / Telegram senders, webhook poster (urllib) | `Alerts`, `Contracts/AlertSender.php`, `AlertWriter.php`, `WebhookPoster.php` | |
| 7 | Edge sync: Cloudflare / AWS WAF (SigV4) / Azure / Google Cloud providers, edge HTTP (urllib), sync | `Edge`, `Contracts/EdgeHttp.php` | `Actions/SyncEdge`, `Actions/KeepOffEdge`, `Events/EdgeSynced` |
| 8 | Remaining and integration: what stage 4 left `todo` (`Settings`, the `SecretBox` contract, the actions that need them: `UpdateSettings`, `ArrangePipeline`, `KeepOffEdge`, and `AllowIp`, `RevokeAllow`, `UnbanIp`, `ResetCounters`, `PruneExpired` with their tests), ASGI and WSGI middleware, release checks, coverage edge cases, README and docs | `src/shieldon/middleware` (new) | the stage 4 and 7 rows above, whose Stage column stays the one the dependency graph gives |
| P1a | The admin panel, first stage (see [PANEL.md](PANEL.md)): the PHP frontend (`resources/panel`), the panel contract (`contracts/panel`) and the screenshot harness copied at `UPSTREAM`, the frontend's gates and its build bundled as package data; the HTML shell, the built files and the logo; accounts, passwords, sessions; the `shieldon admin` command | `src/Laravel/Http/Panel` (`ShellController`, `PanelAssets`, `PanelLogo`, `LogoController::show`), `src/Laravel/Auth` (`Account`, `Accounts`, `PanelAuth`), `src/Laravel/Storage/AccountStore`, `src/Laravel/Console/AdminCommand`, `src/Laravel/Http/Middleware` (`PanelHeaders`, `AuthorizePanel`), `resources/views/panel.blade.php`: outside the Core checklist, as `src/Laravel` is | |
| P1b | The admin panel's sign-in and account (see [PANEL.md](PANEL.md)): the session, signing in and out with two-factor authentication and recovery codes, sudo mode, the account's password and second factor; the CSRF check, the sign-in throttle, the routes' rate limits and the guards of the route table; the replay of the contract's cases and the Login and Account screenshots | `src/Laravel/Http/Panel` (`AuthController`, `AccountController`, `Json`), `src/Laravel/Auth` (`PanelAuth`, `PanelActor`, `TwoFactor`, `TwoFactorPolicy`, `LoginThrottle`), `src/Laravel/Http/Middleware` (`AuthorizePanel`, `RequirePermission`, `RequireConfirmation`), `src/Laravel/Enums` (`AuditEvent`, `AuditActorType`, `TwoFactorMethod`): outside the Core checklist | |
| P1c | Choosing the storage by configuration: `ShieldonConfig` (mapping, JSON, file, environment), `build()` and `Setup` (every store, the firewall's pieces, the panel's options and apps, `migrate()`), `CacheSessionStore`, `shieldon migrate`, the command on the same configuration and `run(argv, config)` | `config/shieldon.php` (`database.connection`, `counters.cache_store`, the panel's options): outside the Core checklist, as `config` is | |
| P2a | The admin panel's read-only pages (see [PANEL.md](PANEL.md)): the dashboard, the rules, the firewall log, the audit log (kept and read back), the users, the settings and the System page with its health checks; the seed's rules, logs, audit, settings and edge sync in the replay; the frontend's words about PHP on these pages | `src/Laravel/Http/Panel` (`DashboardController`, `RuleController::index`/`show`, `LogController`, `AuditController`, `UserController::index`, `SettingsController::show`, `SystemController`, `EdgeController::show`, `EdgeStatus`, `Json`), `src/Laravel/Storage/AuditStore`, `src/Laravel/Audit` (`AuditQuery`, `AuditEntry`, `AuditTrail`), `src/Laravel/System` (`SystemReport`, `Doctor`, `HealthReport`), `src/Laravel/Edge/EdgeSetup`, `src/Laravel/Inspection/PipelineCatalog`: outside the Core checklist | |
| P2c | The pipeline the panel stores, in force in the firewall: one catalogue (`PipelineCatalog`, PHP's `running()` and its checks of the configured classes) and one builder of every built-in stage (`StageFactory`, PHP's `Inspection\StageFactory` and the provider's `crawlersCheckedBefore()`) for the firewall and every page; `RunningPipeline` (PHP: the `PipelineLayout`, `InspectionPipeline` and `Firewall` singletons of `ShieldonServiceProvider::register()`, per request); `build(stages=, factories=, resolver=)`, `Setup.pipeline`, `PanelOptions.pipeline`; the settings' loader moved into the core | `src/Laravel/ShieldonServiceProvider.php` (`register()`, `registerStages()`), `src/Laravel/Inspection/PipelineCatalog.php`, `StageFactory.php`, `PipelineChanges.php`: outside the Core checklist | |

### Contracts and events deferred from stage 1

Stage 1 ports every file of `Contracts` and `Events` whose dependencies are
in stage 1. The others need a class of a later stage, so each lands in the
stage whose code first needs it:

| PHP file | Needs | Stage |
| --- | --- | --- |
| `Contracts/EdgeBlocklist.php` | `Edge/EdgeSet`, `Edge/EdgeSyncFailed` | 4 |
| `Contracts/EdgeStateRepository.php` | `Edge/EdgeSyncRecord`, `Edge/EdgeSyncResult` | 4 |
| `Contracts/LogRepository.php` | `Logs/LogEntry`, `Logs/LogQuery` | 4 |
| `Contracts/SecretBox.php` | `Settings/UnreadableSecret` | 4 |
| `Contracts/ComponentRepository.php` | `Components/Component`, `Components/InvalidComponent` | 3 |
| `Events/VisitorBlocked.php` | `Inspection/Verdict` (stage 2); first dispatched by `Firewall` | 3 |
| `Contracts/AlertSender.php` | `Alerts/Alert`, `Alerts/AlertFailed` | 6 |
| `Contracts/AlertWriter.php` | `Alerts/Alert`, `Alerts/Suppressed` | 6 |
| `Contracts/WebhookPoster.php` | `Alerts/AlertFailed` | 6 |
| `Contracts/EdgeHttp.php` | `Edge/EdgeResponse` | 7 |
| `Events/EdgeSynced.php` | `Edge/EdgeSyncResult` (stage 4); first dispatched by `Actions/SyncEdge` | 7 |

A file ported before its PHP test file has interim Python tests for coverage
(`tests/enums/test_enums.py`, `tests/events/test_events.py`,
`tests/edge/test_edge_values.py`, `tests/contracts/test_protocols.py`;
stage 2: `tests/actions/test_ban_ip.py` (the port of `BanIpTest` since stage 8), `tests/components/test_glob.py`,
`tests/storage/test_paging.py`, `tests/storage/test_in_memory_counter_store.py`
(its own cases; the `CounterStore` and `RuleRepository` contract cases it and
the former `test_in_memory_rule_repository.py` ran moved into
`tests/contracts` in stage 4), `tests/inspection/test_verdict.py`,
`tests/inspection/test_inspection_pipeline.py`; stage 3:
`tests/pipeline/test_stage_description.py` (every `StageDescriptionTest` case
on `BuiltinStages.CLASSES` but the check of each settings prefix against
`SettingsSchema`, which arrived in stage 8), `tests/test_coverage_edges.py`
(the `CoverageEdgesTest` cases whose code is ported; the slider cache case
arrived with the CAPTCHAs in stage 5); stage 4: `tests/edge/test_desired_blocklist.py`
and `tests/edge/test_edge_values.py` (`EdgeSet`, `EdgeSyncFailed`,
`EdgeSyncResult.summary()`), which became the ports of
`DesiredBlocklistTest` and `EdgeValuesTest` in stage 7,
`tests/storage/test_setting_values.py`, and the stores added to
`tests/contracts/test_protocols.py`; stage 5: `tests/http_client/` (the
urllib client against a loopback server, and `HttpRequest` / `HttpResponse`),
`tests/imaging/` (the PNG coder, canvas, quantizer and font), `tests/test_php.py`
(`random_int()`), and the CAPTCHAs, form posters and HTTP clients added to
`tests/contracts/test_protocols.py`); the PHP cases arrive with their test
file's stage.

### New modules (no PHP counterpart)

| Python module | Stage | Why |
| --- | --- | --- |
| `src/shieldon/_version.py` | 0 | the package version (`version()`), which `Firewall.VERSION` gives (see the deviation table); in stage 0 the placeholder for the coverage gate |
| `scripts/php_deps.py`, `tests/data/php_core_deps.json`, `tests/test_porting.py` | 0 | keep the Stage column honest against the PHP dependency graph |
| `src/shieldon/contracts/event_dispatcher.py` | 1 | PSR-14 `EventDispatcherInterface` and `StoppableEventInterface` as Protocols |
| `src/shieldon/contracts/cache.py` | 1 | PSR-16 `CacheInterface` as a Protocol (`get` / `set` / `delete` / `has`), for `CachedResolver` and stage 4's `CacheCounterStore` |
| `src/shieldon/_php.py` | 1 | PHP's ASCII-only `trim()` / `strtolower()` / `strtoupper()` and `get_debug_type()` names, where a comparison or a message depends on them; stage 2 adds `intdiv()` (rounds toward zero, for the filter windows); stage 3 adds `try_from()` (an enum's `tryFrom()` on a value that may not be a string, for the component forms); stage 5 adds `random_int()` (PHP's `random_int()`, inclusive, on `secrets.randbelow()`); `is_int()` (PHP's `is_int()`, false for a `bool`) and `refuse_one_string()` (`TypeError` for one string where PHP's `array` type wants a list) came with the review fixes |
| `src/shieldon/contracts/sql_connection.py` | 4 | the PEP 249 connection and cursor the SQL stores use, as Protocols (`SqlConnection`, `SqlCursor`), in place of `PDO`; `_php.py` gains `nests_to()` (`json_decode()`'s depth limit, shared by the honeypot traps and the stored settings) |
| `tests/fakes/scripted_connection.py` | 4 | a DB-API connection that records each statement and answers from a script, to check the MySQL and PostgreSQL SQL without their drivers |
| `src/shieldon/contracts/http_client.py` | 5 | PSR-18 `ClientInterface` as a Protocol |
| `src/shieldon/http_client/message.py` | 5 | `HttpRequest` / `HttpResponse` frozen dataclasses (method, URL, header pairs, body bytes; `header(name)` joins repeats with ", ") in place of PSR-7 / PSR-17; outside `contracts/`, where only Protocols live |
| `src/shieldon/http_client/errors.py` | 5 | the PSR-18 exception family (`HttpClientError`, `NetworkError`, `RequestError`) |
| `src/shieldon/http_client/urllib_client.py` | 5 | the default `HttpClient` on `urllib.request` (PHP has none: the user brings a PSR-18 client) |
| `src/shieldon/captcha/_signing.py`, `src/shieldon/captcha/_encoding.py` | 5 | internal helpers the drivers share, kept out of the public API: the token HMAC (`mac()`, inlined `hash_hmac()` calls in PHP) and PHP's `rawurlencode()` / `http_build_query(..., PHP_QUERY_RFC1738)` |
| `src/shieldon/imaging/canvas.py`, `png.py`, `quantize.py`, `font.py` | 5 | what the CAPTCHAs used GD for, in the standard library: an RGB / RGBA raster (pixels, rectangles, translucent spans, thick lines, bilinear resampling), a PNG encoder (true colour and palette) and decoder (every colour type, bit depth and Adam7), median-cut reduction to 256 colours (`imagetruecolortopalette()`), and a 5x7 bitmap font for the image CAPTCHA |
| `src/shieldon/edge/_url.py` | 7 | PHP's `rawurlencode()`, `rawurldecode()` and `http_build_query(..., PHP_QUERY_RFC3986)` on UTF-8 bytes, for the SigV4 canonical request and the OAuth forms |
| `src/shieldon/edge/_wait.py` | 7 | the `Pause` callable type (`Callable[[int], object]`, milliseconds) and its default `sleep_millis()` (`time.sleep()`), PHP's `usleep()` closure |
| `src/shieldon/edge/_rsa.py` | 7 | RSASSA-PKCS1-v1_5 with SHA-256 from an unencrypted PEM key (PKCS #8 or PKCS #1), in pure Python: what `GoogleServiceAccount` asked of `openssl_sign()`; see the deviation below |
| `tests/data/google_test_key.pem`, `google_test_key_pkcs1.pem`, `google_test_key.modulus` | 7 | a 2048-bit RSA key made by OpenSSL for the tests only, in both PEM forms, and its modulus as OpenSSL prints it; `FakeGoogleCloud` checks each JWT against that modulus, and `tests/edge/test_rsa.py` against signatures OpenSSL made |
| `tests/edge/test_rsa.py` | 7 | the signer against OpenSSL's signatures, and every malformed or inconsistent key it refuses |
| `src/shieldon/middleware/wsgi.py`, `src/shieldon/middleware/asgi.py` | 8 | the framework integration layer, the Python counterpart of `src/Laravel`'s `FirewallMiddleware`: the WSGI (PEP 3333) and ASGI (ASGI 3) adapters |
| `src/shieldon/middleware/guard.py` | 8 | `Guard` and `GuardResponse`: the protocol-free decision both adapters share (recognise the challenge form, inspect, check an answer with `ResolveChallenge`, answer with a page or a redirect), usable directly from a server that is neither WSGI nor ASGI; the `SessionId` and `GuardSource` types the adapters take |
| `src/shieldon/http/_uri.py` | 8 | what `quote()` keeps of a path and a query, shared by `VisitorFactory` and the adapters |
| `src/shieldon/middleware/pages.py` | 8 | the `Pages` Protocol and `DefaultPages`, the block and challenge pages (Laravel's Blade views) |
| `tests/middleware/`, `tests/fakes/protected_site.py` | 8 | the middleware end to end (allowed, banned, the CAPTCHA solved, queued, WebSockets, the worker thread) on a site wired as the README shows |
| `tests/test_exceptions.py` | 8 | every exception with fields of its own survives pickling with them |
| `tests/test_release.py` (its second case), `docs/guide/` | 8 | the documentation, and a check that every `shieldon` import and relative link in it resolves |
| `src/shieldon/panel/` | P1a | the admin panel's server: `Panel` (the dispatcher, sessions and headers), `routes.py` (`ROUTES`, one `PanelRoute` per contract operation, `PAGES`), `AsgiPanel`, `WsgiPanel`, `PanelOptions`, `PanelRequest` / `PanelResponse`, `PanelAssets` (Vite's manifest), `Shell` (the Blade view); `accounts/` (`Account`, `Accounts`, the `AccountStore` Protocol, `InMemoryAccountStore`, `SqlAccountStore`), `auth/` (`PasswordHasher`, `PanelAuth`, `PanelActor`), `sessions/` (`PanelSession`, `SignIn`, `Sessions`, the `SessionStore` Protocol, `InMemorySessionStore`, `SqlSessionStore`), `logo/` (`PanelLogo`, the `LogoStore` Protocol, `NoLogoStore`), `storage/panel_schema.py` (the `panel_users` and `panel_sessions` tables, `PANEL_TABLES`); its Protocols live with it, not in `shieldon/contracts`, which holds Core's |
| `src/shieldon/panel/static/` | P1a | the frontend's build, package data (`resources/panel`, `npm run build`) |
| `src/shieldon/enums/panel_locale.py` | P1a | `PanelLocale`, `Shieldon\Laravel\Enums\Locale` (with `TextDirection::of()` for the panel's 15 locales) |
| `src/shieldon/cli/`, `src/shieldon/__main__.py` | P1a | the `shieldon` command (console script and `python -m shieldon`), `artisan shieldon:admin`'s `create`, `password` and `list` |
| `resources/panel/`, `resources/panel-fixtures/`, `contracts/panel/`, `scripts/panel-screenshots*.mjs`, `scripts/panel-check.sh`, `scripts/panel-diff.sh` | P1a | the copies from the PHP repository and their scripts (PANEL.md) |
| `tests/panel/`, `tests/cli/`, `tests/fakes/panels.py`, `tests/fakes/panel_cases.py` | P1a | the panel and the command, and the replay of the contract's cases this stage serves |
| `src/shieldon/panel/api/`, `call.py`, `audit/`, `limits/`, `auth/` (`TwoFactor`, `TwoFactorPolicy` and its stores, `LoginThrottle`, `PanelSecretBox`), `sessions/challenge.py` | P1b | the API's handlers (`AuthApi`, `AccountApi`, Laravel-style validation and answers), the call a handler sees, the audit hook (`PanelAudit`, `AuditRecord`, `Auditor`), the rate limits (`RateLimiter`, the `LimitStore` Protocol, `InMemoryLimitStore`, `SqlLimitStore`; the `panel_limits` and `panel_files` tables) |
| `src/shieldon/enums/audit_event.py`, `audit_actor_type.py`, `two_factor_method.py` | P1b | `Shieldon\Laravel\Enums\AuditEvent`, `AuditActorType`, `TwoFactorMethod` |
| `scripts/panel_dev_server.py`, `scripts/panel-screenshots.sh`, `tests/fakes/json_schema.py`, `tests/fakes/recording_audit.py` | P1b | the seeded development server and the screenshot run, the contract's JSON Schema subset, an audit that keeps its records |
| `src/shieldon/config/` | P1c | the configuration: `ShieldonConfig` and its sections, `ConfigError`, `build()` and `Setup`; it imports the panel to build it, as only `panel` and `cli` otherwise may |
| `src/shieldon/enums/database_driver.py`, `store_driver.py` | P1c | `DatabaseDriver` (`database.driver`) and `StoreDriver` (`counters.driver`, `panel.sessions.driver`): strings in `config/shieldon.php`, the same values in the three ports |
| `src/shieldon/panel/sessions/cache_session_store.py` | P1c | `CacheSessionStore`, the panel's sessions in any `Cache` (PHP: Laravel's cache session driver) |
| `tests/config/`, `tests/cli/test_main.py` | P1c | every driver the configuration builds without a server (memory, SQLite, the scripted MySQL and PostgreSQL connections), the servers when tests/fakes/databases.py has them, and the command on the configuration |
| `src/shieldon/panel/audit/` (`AuditLog`, `AuditEntry`, `AuditQuery`, `InMemoryAuditLog`, `SqlAuditLog`, `audit_values.py`), `storage/panel_schema.py` (`panel_audit`) | P2a | the audit log, kept and read back by the Audit page (PHP: `Storage\AuditStore`, `Audit\AuditQuery`, `AuditEntry`, `AuditTrail`) |
| `src/shieldon/panel/firewall/` | P2a | the firewall as the pages read it: `PanelFirewall`, `PipelineChanges`, `EdgeSetup`, `EdgeStatus` (the settings' loader and the pipeline's catalogue moved into the core in P2c) |
| `src/shieldon/pipeline/pipeline_catalog.py`, `stage_factory.py`, `stage_context.py`, `running_pipeline.py`, `src/shieldon/settings/settings_loader.py`, `default_settings.py`, `src/shieldon/contracts/pipeline.py` | P2c | the pipeline the firewall runs as the panel stores it (PHP's Laravel layer: `PipelineCatalog`, `StageFactory`, `SettingsLoader`, the provider's singletons): `PipelineCatalog` (`DEFAULT_STAGES`, `StageMaker`), `StageFactory`, `StageServices` and `StageContext`, `RunningPipeline` and `PipelineState`, `SettingsLoader` (the static layer over `DEFAULT_SETTINGS`, the stored one over it), the `Pipeline` Protocol `Firewall` takes |
| `tests/pipeline/test_pipeline_catalog.py`, `test_stage_factory.py`, `test_running_pipeline.py`, `tests/middleware/test_pipeline_in_force.py` | P2c | the catalogue, the builder and the version cache, and real requests through the middleware with the stored layout changed (on SQLite, MySQL and PostgreSQL where SQL is involved) |
| `src/shieldon/panel/system/` | P2a | the System page: `SystemReport`, `Doctor` (`shieldon:doctor`'s checks that hold here), `HealthReport`, `SystemFacts` |
| `src/shieldon/panel/api/firewall_api.py`, `panel_api.py`, `query.py` | P2a | the read-only pages' handlers and the lists' query checks (Laravel's validator messages) |
| `src/shieldon/enums/health_status.py`, `storage_status.py` | P2a | the contract's `HealthCheck.status` and `StorageEntry.status` (PHP: strings of `SystemReport`) |
| `resources/panel/src/i18n/port/` | P2a | this port's words over the copied dictionaries (PANEL.md) |
| `tests/panel/test_audit_logs.py`, `test_read_pages.py`, `test_panel_firewall.py`, `test_system_report.py` | P2a | the audit log on both stores, the read-only pages beyond the cases, the firewall's setup and the System page |

## Deviations from PHP

Every intentional behavioural or structural difference is listed here.

| Area | PHP | Python | Why |
| --- | --- | --- | --- |
| HTTP client | PSR-18 client + PSR-17 factories supplied by the user | `urllib.request` default implementation behind a Protocol | stdlib only; users can still inject their own client |
| Request input | PSR-7 `ServerRequestInterface` | WSGI `environ` / ASGI `scope` dicts | no framework or PSR-7 types in Python |
| SQL | PDO with MySQL, PostgreSQL and SQLite, all tested in CI | DB-API 2.0; only `sqlite3` is tested in CI | stdlib only; MySQL / PostgreSQL drivers are third-party |
| Image CAPTCHA | GD, its built-in font 5, `imagecopyresampled()` | `shieldon.imaging` (pure-stdlib PNG encoder); a 5x7 bitmap font drawn with 2x2 dots and scaled up bilinearly, the same lines and noise pixels | no Pillow; output is a valid PNG of the same size, not pixel-identical |
| Slider CAPTCHA backgrounds | any picture GD reads (PNG, JPEG, GIF, WebP); `getimagesize()` checks it | PNG only, checked from its header (signature and IHDR); "must be a readable PNG file" in place of "a readable PNG, JPEG, GIF or WebP file"; a background over 12 megapixels is refused from its header as in PHP | the standard library has no JPEG, GIF or WebP decoder |
| Slider CAPTCHA picture format | a JPEG (quality 70) of a background photo when GD has JPEG, else a 256-colour PNG; a drawn picture always a PNG | always a 256-colour PNG (median cut, no dithering); the piece an RGBA PNG. `SliderCaptchaTest`'s JPEG / PNG pair is ported as `test_sends_a_photo_as_png_and_a_drawn_picture_always` | no JPEG encoder in the standard library; a 320x160 picture stays well under 20 KB |
| Slider CAPTCHA drawing | GD (`imagefilledellipse()`, `imagefilledpolygon()`, `imagecopyresampled()`, alpha 0..127) | `shieldon.imaging`: the same shapes, bands, grain, shading and decoy, alpha 0..127 turned into 8 bits as GD writes PNG alpha; random numbers from `secrets` (`_php.random_int()`) | not pixel-identical; the fixture still decodes and verifies, and the markup around the images is compared with it |
| Panel tables | `shieldon_users` is a Laravel migration's; sessions are Laravel's | `PANEL_TABLES` in `shieldon.panel.storage.panel_schema` (`panel_users`, `panel_sessions`, `panel_limits`, `panel_files`, so `shieldon_panel_users` by default), created by `PanelSchema`, not `SqlSchema`, whose tables stay PHP's; `Database.table(name, among)` names them, so Core lists none of them; passwords are PBKDF2-HMAC-SHA256 PHC strings, not Laravel hashes | named apart from PHP's `shieldon_users`, so in a database a Python app and a PHP app share, neither reads or writes the other's accounts; the three ports share the hash format |
| Panel secrets and counters | TOTP secrets sealed by Laravel's encrypter (`APP_KEY`, AES); the sign-in throttle and route limits on Laravel's cache (`RateLimiter`, `ThrottleRequests`) | `PanelSecretBox` keyed by `PanelOptions.secret_key`: encrypt-then-MAC built on HMAC-SHA256 (counter-mode key stream, tag checked first); `RateLimiter` over a `LimitStore` (in memory or `panel_limits`), keys kept as SHA-256 | the standard library has no cipher and the port has no runtime dependency; the limits count as Laravel's do (a window from the first hit), so the contract's `Retry-After` and `X-RateLimit-*` come out the same |
| Configuration | `config/shieldon.php`: `database.connection` names a Laravel connection (`config/database.php`), `counters.cache_store` and the panel's a Laravel cache store, the sessions Laravel's; `SHIELDON_DB_CONNECTION` and the like | `ShieldonConfig`: `database.driver` (`memory`, `sqlite`, `mysql`, `pgsql`) with a SQLite `path` or the app's DB-API `connection` object (or a function opening one), `counters.driver` / `panel.sessions.driver` (`database`, `cache`, `memory`) with the app's `Cache` object; loaded from a mapping, JSON, a file or `SHIELDON_DB_*`, `SHIELDON_COUNTERS_DRIVER`, `SHIELDON_PANEL_*`, the configuration winning over the environment; `build()` returns the stores instead of binding them in a container | Python has no framework whose connections and caches a key could name; the keys and their meaning are the same in the three ports |
| Panel assets | published to `public/vendor/shieldon` by `artisan shieldon:install`; the shell warns when the copy is missing or stale | served by the panel under `{panel path}/static/`, read with `importlib.resources`; the shell warns only when the build is missing | a wheel always holds its build; see PANEL.md for every difference of the frontend copy |
| CAPTCHA scripts and stylesheet | read from `__DIR__ . '/scripts/...'` | `importlib.resources` (`Html.LIB` / `INLINE`, `SliderCaptcha.SCRIPT` / `STYLESHEET`, `ProofOfWorkCaptcha.SCRIPT` are `Traversable`s, plain `Path`s when installed as files); `Html.script()` takes a `str`, a `Path` or a `Traversable` | a package imported from a zip (zipimport, zipapp) has no files on disk |
| Slider scaled-copy cache | `keep()` writes `imagepng()` to the copy's name plus a random suffix (`bin2hex(random_bytes(4))`), `chmod()`s it to 0600 and `rename()`s it into place, then lists the directory with `scandir()` and removes the family's other copies by string comparison (never `glob()`); `cached()` checks `fileowner()` against `posix_geteuid()`; the stamp uses `filemtime()` | the same steps (random-suffixed temporary name, string comparison of `os.listdir()` names), except that the temporary file is created with `os.open(O_CREAT \| O_EXCL, 0o600)`, so it is never readable by others even for a moment, and moved with `os.replace()`; the owner comes from `os.stat()` against `os.geteuid()` where the platform has it, and the test of another user's copy monkeypatches `os.geteuid()` instead of running as root; the stamp uses `int(st_mtime)`, the whole seconds `filemtime()` returns; "another process" tests run `sys.executable` | stdlib equivalents; `O_EXCL` with the mode closes the window between writing and `chmod()` |
| Slider and script caches | static arrays per PHP request (the scaled backgrounds keyed by the whole stamp: path, mtime, size, width, height) | process-wide dicts guarded by a `threading.Lock` (`SliderCaptcha._shapes`, `_pictures`; `Html._scripts`). `_pictures` is keyed by (real path, width, height) and holds the stamp of the version it caches: a new version of a file replaces the old picture instead of adding one, so memory stays at one scaled picture per background and puzzle size for the life of the process | a Python process serves many requests from several threads and lives far longer than a PHP request |
| Slider background decoding cost | GD decodes in C | the PNG decoder is pure Python, about 0.6 s a megapixel (a 12-megapixel background, the largest accepted, takes several seconds), once per process; set `cache_directory` so the scaled copy is decoded instead, and prefer backgrounds already scaled to about twice the puzzle size (640 x 320 for the default) | stdlib only; the cost is paid once per process and file version, not per request |
| PNG transparency (`tRNS`) | GD reads palette alphas and the transparent grey / RGB colour, and the truecolor copy lays them over black | the same: palette alphas from `tRNS`, the one grey or RGB sample it names (matched on the whole 16-bit sample) fully transparent, laid over black in RGB | parity |
| Slider "answers posted at once" test | ten PHP `Fiber`s suspended inside the store | ten threads meeting at a `threading.Barrier` inside a wrapping store | Python has no fibers; threads interleave the same way |
| One string for `SliderCaptcha` backgrounds | refused by the `array` type | `TypeError` "... not one string"; a path may be a `str` or an `os.PathLike` | a `str` is iterable in Python and would read as one path per character |
| `HasStyles` | an interface a CAPTCHA `implements` | an `abc.ABC` with an abstract `styles()` | nominal, as `Resettable` |
| `Html::script()` with "</script" or "<!--" | `LogicException` | `ValueError` with the PHP message | Python has no `LogicException` |
| `Html::js()` | `json_encode()` with `JSON_HEX_*` and `JSON_THROW_ON_ERROR` | a hand-written encoder that matches `json_encode()` with those flags (`\/`, `\u003C` ..., lowercase hex, astral characters as surrogate pairs); a lone surrogate raises `ValueError` "Malformed UTF-8 characters, possibly incorrectly encoded" | same output byte for byte |
| `ReCaptchaV3` `min_score` | `$minScore < 0.0 \|\| $minScore > 1.0` lets NaN through (no token then passes) | NaN is refused with the same `ValueError` message ("... NAN given."); numbers in messages are written as PHP's `%s` writes a float (`1.0E-5`, `1.25E+20`, `INF`) | a NaN threshold is a configuration mistake that would challenge every visitor forever |
| `Psr18FormPoster` answers | any JSON value decoded to an array (`json_decode(..., true)`) | only a JSON object is an answer; a list, a scalar, NaN / Infinity, or JSON nested 512 deep or more (`json_decode()`'s default depth, counted by `_php.nests_to()`) is `None` | a JSON list has no `success` key, so the verdict (refused) is the same |
| `UrllibClient` | none (the user brings a PSR-18 client, which may follow redirects) | http and https only (`RequestError` otherwise), redirects not followed, a 5 s timeout per socket operation (connecting, each read: urllib has no whole-request deadline, so an endpoint that drips bytes can hold a request longer) and a 16 MiB response limit by default; an HTTP error status is a response, not an exception, and a failure while reading any body (a timeout, a reset, a body shorter than its `Content-Length`) is a `NetworkError` | the verify endpoints answer directly; a limit keeps a hostile endpoint from filling memory |
| Secrets as text (`ImageCaptcha`, `ProofOfWorkCaptcha`, `SliderCaptcha`) | PHP strings are bytes | a `str`, MACed as `_php.utf8_bytes(secret)`; its length checked in bytes | PHP's bytes and Python's text agree on every UTF-8 secret |
| Test file names | `Psr18*Test`, `Pdo*Test`, `PlainPhp*Test` | `test_urllib_*`, `test_sql_*`, `test_plain_python_*` | names follow the Python implementations |
| HTTP layering | each `Psr18*` class takes a PSR-18 client plus PSR-17 request and stream factories | each `Urllib*` class takes one `HttpClient` (`send(HttpRequest) -> HttpResponse`); `UrllibClient` is the default | Python has no PSR-7/17/18 ecosystem to plug into; one small transport Protocol keeps the same seam (inject a fake or your own client) without factories. The `FormPoster` / `WebhookPoster` / `EdgeHttp` contracts above it are unchanged |
| PSR-14 Protocol name | `Psr\EventDispatcher\EventDispatcherInterface`, implemented by `Dispatch\EventDispatcher` | Protocol `EventDispatcherInterface`, implementation `EventDispatcher` | a Protocol never shares its name with an implementation |
| `tests/Core/Fakes/TestDatabases.php` | `TestDatabases` | `tests/fakes/databases.py` | `test_*.py` would be collected by pytest as a test module |
| Shipped edge ranges | `Http/EdgeRanges/<edge>.php`, refreshed files written as PHP and loaded with `require` | `shieldon/http/ranges/<edge>.json` (package data); `EdgeRanges.export()` / `write()` write JSON, `file()` names `<edge>.json`, `load()` reads it with `json` | loading a refreshed `.py` would run code from a writable directory; JSON is read as data. Same fields (`updated`, `source`, `ranges`, plus a `_comment` saying how to refresh), same checks |
| `EdgeRanges::toArray()` / `fromArray()` | arrays | `EdgeRanges.to_dict()` / `from_dict()`; JSON documents are read as PHP reads them (a list or an object holding the ranges both count) | Python naming |
| A broken refreshed ranges file | PHP's own error (`require` of a bad file) in `ProxyRanges::$problem` | a file that is not UTF-8 JSON reads as "not a list of ranges written by Shieldon" | JSON has one failure mode for the reader |
| `VisitorFactory::fromGlobals()` | reads `$_SERVER` and the native session | none: Python has no process-wide request; its test is ported as `test_builds_a_visitor_from_a_wsgi_environ` | |
| `VisitorFactory::fromServerRequest()` (PSR-7) | a `ServerRequestInterface` | `from_asgi_scope(scope)` (client host, `headers` joined with ", " when repeated but a repeated Cookie joined with "; ", `raw_path` or `path` encoded back, `method`) and `from_wsgi_environ(environ)` (`REQUEST_URI` or `RAW_URI` when the server gives one, else `SCRIPT_NAME` + `PATH_INFO` encoded back); `from_server_params()` keeps the PHP behaviour; `from_request(remote_addr, *, method, target, headers, cookies, session_id)` (stage 2; every argument after the address keyword-only, so new ones can be added later) takes a plain description of a request for any other server: headers as a mapping or pairs (repeats joined with ", ", Cookie with "; "), cookies added to the Cookie header (a name that is not a token or a value with ";", ",", white space or a control character is refused with ValueError), the target read as REQUEST_URI. PHP's PSR-7 `getHeaderLine()` joins a repeated Cookie with ", " too; joining it with "; " is intentional: HTTP/2 sends each cookie in a header field of its own (RFC 9113 section 8.2.3), and ", " would hide every cookie after the first from `Visitor.cookie()`, so the cookie filter would challenge HTTP/2 browsers | WSGI and ASGI are Python's request shapes |
| `SystemResolver` lookups | `gethostbyaddr()` returning the address on failure, `dns_get_record()` records with `ip` / `ipv6`; warnings silenced | `reverse(ip) -> str \| None` (default `socket.gethostbyaddr`), `forward(hostname) -> Iterable[object] \| None` of addresses (default `socket.getaddrinfo`, TCP, IPv4 and IPv6); `OSError` and `UnicodeError` from a lookup find nothing | Python reports lookup failures as exceptions, not warnings; the PHP test of the error handler is ported as `test_keeps_lookup_failures_away_from_the_caller` |
| IPv6 text form | the C library's `inet_ntop()` | `net.ip_address.inet_ntop()`, which writes what glibc writes (`::ffff:0.0.0.0`, `::1.2.3.4` for the IPv4 forms) on every Python version | Python's `ipaddress` writes IPv4-mapped addresses differently before and after 3.13 |
| IP validation | `filter_var(FILTER_VALIDATE_IP)` + `inet_pton()` | `ipaddress.ip_address()` on ASCII text without `%` | the two agree on what an address is; `ipaddress` alone would take a zone id |
| `IpRange::mask()` | on `IpRange`, called by `IpAddress` (the two classes use each other) | `net.ip_address.mask()`, re-exported as `IpRange.mask()` | Python modules cannot import each other at load time |
| Percent-decoding (`RequestPath`) | `rawurldecode()`, bytes in, bytes out | `urllib.parse.unquote(errors="surrogateescape")`: "+" stays, a byte that is not UTF-8 is kept as a surrogate escape | Python strings are text; nothing is lost or replaced |
| `Logo` image check | GD's `getimagesizefromstring()` | a reader of the PNG IHDR, JPEG start-of-frame and WebP VP8 / VP8L / VP8X headers that follows `getimagesize()` (signature, then a size of at least 1 x 1; for WebP only "RIF" of "RIFF" is checked, as in PHP) | stdlib only |
| Raw request paths outside ASCII (`VisitorFactory`) | `REQUEST_URI` is bytes, so "/café" sent raw and "/caf%C3%A9" decode to the same bytes | the raw target is turned back into bytes (ASGI `raw_path`; WSGI `REQUEST_URI` / `RAW_URI`, or `SCRIPT_NAME` + `PATH_INFO`, from latin-1, PEP 3333, or as UTF-8 when a server that breaks PEP 3333 hands over a character beyond latin-1, which no native string holds (the WSGI middleware reads its paths and query alike); `from_server_params()` text as UTF-8) and every byte outside ASCII is percent-encoded before `RequestPath` reads it. `Visitor.path` therefore holds "/caf%C3%A9" for both spellings where PHP keeps the raw bytes; `router_path` and `normalized_path` are "/café" for both, as in PHP | `unquote()` reads %XX as UTF-8 but leaves a latin-1 character alone: without this a path rule on a non-ASCII path could be bypassed by sending the path as raw UTF-8 |
| Absolute-form request targets (`VisitorFactory::path()`) | `parse_url($target, PHP_URL_PATH)`, "/" when it gives no string | `_url_path()`, a port of the steps of php_url_parse_ex2() that decide the path (scheme, port, user info, host, IPv6 brackets, `strtol()` ports, control characters in the path replaced by "_"); compared with PHP 8.4 on two sets of 60,000 generated targets, no difference ("example.com:80/x" is "/x", "http:///x" and "http://h:99999/x" are "/") | `urllib.parse.urlsplit()` reads malformed and authority-form targets differently |
| SVG root check (`Logo`) | `preg_match()` of `\A\s*(?:<\?xml\s[^>]*\?>\s*)?(?:(?:<!--.*?-->\|<!DOCTYPE[^>\[]*(?:\[.*?\])?\s*>)\s*)*<svg[\s>]` | the prolog is walked item by item, each comment ending at its first "-->" and each document type at its ">" or its first "]" + ">", in linear time | the pattern backtracks for exponential time over a run of comments that no `<svg` follows (about 400 bytes hang Python's `re`). PCRE stops at `pcre.backtrack_limit`, `preg_match()` returns false and PHP refuses the file as unsupported; Python refuses it as unsupported too. PHP may also backtrack to stretch a comment over a later "-->" ("<!-- a --> x --> <svg"), which is not well-formed XML: Python refuses that as unsupported where PHP goes on to the unsafe-SVG checks |
| Private constructors (`Logo`, `Permissions`, `IpRange`, `IpSet`) | `private function __construct()`; built only through `fromBytes()`, `of()`, `parse()`, ... | a public constructor that runs the same checks: `Logo(data)` is `Logo.from_bytes(data)`, `Permissions(list)` is `Permissions.of(list)`, `IpRange(notation)` is `IpRange.parse(notation)`, `IpSet(entries)` is `IpSet.of(entries)`. The dataclasses take no field values (`init=False`), so neither the constructor nor `dataclasses.replace()` builds one that skipped them | Python has no private constructors; checking in the constructor keeps the invariant PHP's private constructor guarantees |
| `bool` for an `int` (`Timestamp.at()` / `plus()`, `FrozenClock`, a `Component` id, so `from_dict(..., id=True)` and `with_id(True)` too) | refused by `strict_types` | refused with TypeError; `ComponentRepository` asks the same of its implementations | Python's `bool` is an `int` |
| `is_int()` on a value read from a verdict's context (`Firewall`'s escalation count, `TemporaryBans::announce()`'s window, the `retry_after` and `position` the middleware shows) | `is_int(true)` is false | `_php.is_int()`: an `int` that is not a `bool` | `isinstance(True, int)` is true in Python |
| `bool` for a `bool` (`Condition` `negate`) | refused by `strict_types` | refused with TypeError, as `from_dict()` already refuses it with InvalidComponent; `matches()` compares with `is not`, so a truthy 1 would turn the condition around | Python does not check argument types |
| `Visitor` equality | objects compare by identity | a frozen dataclass compared by value and explicitly unhashable (`__hash__ = None`), since its headers are a mapping | |
| `Dialect::of(PDO)` | the PDO driver name | `Dialect.of(connection)` from the DB-API driver's module: `sqlite3`; `pymysql`, `MySQLdb`, `mysql` (Connector), `mariadb`; `psycopg`, `psycopg2`, `pg8000` | DB-API connections do not name their database. Stage 4 must also translate placeholders: `Dialect.upsert()` writes `?` (qmark, as PDO), which `sqlite3` takes but the MySQL and PostgreSQL drivers do not (`format` / `pyformat`); the SQL stores will pick the placeholder from the driver module's `paramstyle` |
| Times | `DateTimeImmutable` in any zone | aware `datetime`s; `FrozenClock`, `Timestamp` and the value objects keep UTC, `Timestamp.of()` (PHP's `getTimestamp()`) refuses a naive one | a naive datetime has no moment |
| `Totp::step()`, `Base32::decode()` | `intdiv()` (toward zero), bit strings | `abs(t) // 30` with the sign put back; integer bit arithmetic, leftover bits dropped at any length | same results; Python's `//` floors and `base64.b32decode` refuses unpadded lengths PHP accepts |
| Enum cases | `Reason::IpAllowed` | `Reason.IP_ALLOWED` | PEP 8 constants; the values, which are stored, are PHP's |
| Value-object lists | PHP arrays | tuples on frozen objects (`ProxyRanges.ranges`, `SettingsUpdated.stored`); `Permissions.to_list()` for `toArray()` | frozen means immutable all the way down |
| A ban on a verdict other than a deny (`Verdict`) | `LogicException` | `ValueError` with the PHP message | Python has no `LogicException`; a bad argument is a `ValueError` |
| `Escalation` messages | "Escalation resetAfter must not be shorter than within." | "Escalation reset_after must not be shorter than within." (and `reset_after` in the "at least 1" message) | the message names the Python parameter |
| One string for a list of fragments (`UserAgentRule`, `HeaderRule`) | refused by the `iterable` type | `TypeError` "The ... fragments must be a list of strings, not one string." | a `str` is iterable in Python and would read as one fragment per character |
| `StageDescription.for_class()` of a class | the PHP class name with its namespace ("App\Firewall\GeoRule") | the module and qualified name ("app.stages.GeoRule"); `short_name()` cuts at "." or "\". A character no stage id may hold becomes "_", so a class defined in a function ("app.make.<locals>.GeoRule") is "app.make._locals_.GeoRule" | Python's names; a PHP-style string id still works; a PHP class name always fits the id pattern, a Python qualified name may not |
| Refused probe patterns quoted in a message | the first 77 bytes, which may end inside a UTF-8 character | the first 77 bytes, cut back to a whole character | Python strings hold characters, not bytes |
| `TrapSet` time | any `DateTimeImmutable` | an aware `datetime`; a naive one is refused with `ValueError` | a naive datetime has no moment |
| `generated_at` of a trap file | the `GENERATED_AT` pattern, then `new DateTimeImmutable()`, which rolls an impossible date over ("2026-02-30" is 2 March) | the same pattern, then `datetime.fromisoformat()`, which refuses an impossible date as not a time; written back with `isoformat()` in the ATOM form | stricter only for dates no tool writes |
| `json_decode()` of a trap file | `JSON_THROW_ON_ERROR`, depth 8 | `json.loads()` with PHP's limits and words: "Syntax error" (also for NaN and Infinity, which PHP refuses), "Maximum stack depth exceeded" (more than 7 nested arrays or objects, as PHP counts them; also a `RecursionError`), "Malformed UTF-8 characters, possibly incorrectly encoded"; an object with keys "0", "1", ... in order reads as a list, as `array_is_list()` sees it; a `true` version is refused as PHP's strict `in_array()` refuses it (in Python `True == 1`) | same files accepted and refused, same messages |
| `TrapFile` change detection | `stat()` dev, inode, size and the mtime and ctime in seconds | the same fields with `st_mtime_ns` / `st_ctime_ns` | a finer stamp notices an edit within the same second too |
| `TrapFile.write()` | `tempnam()`, `rename()`, `RuntimeException` | `tempfile.mkstemp()` in the same directory, `chmod 0640`, `os.replace()`; `RuntimeError` with the PHP messages; the temporary file is removed when the rename fails | stdlib equivalents |
| `TrapGenerator` randomness | `Random\Randomizer` (default engine `Secure`) | a `Randomizer` Protocol (`randint`, `shuffle`) defaulting to `secrets.SystemRandom()`; tests pass a seeded `random.Random`. It stays in `honeypot/trap_generator.py` rather than `contracts/`: it is no I/O seam and only the generator takes it, as PHP's `Randomizer` is a constructor argument of `TrapGenerator` alone | `random` is banned in `src`; the CSPRNG stays the default |
| `TrapGenerator.generate()` keywords | refused by the `array` type when one string is given | `TypeError` "The keywords must be a list of strings, not one string." | a `str` is iterable in Python and would read as one keyword per letter |
| `TrapFile` on a path that is not a regular file | `is_file()` before `file_get_contents()`: "cannot be read" | `stat.S_ISREG()` on the same `stat()` before `open()`: "cannot be read" (after the size check, as in PHP) | same result; checked explicitly so a FIFO never blocks a request in `open()` |
| `InMemoryCounterStore`, `InMemoryRuleRepository` | per PHP request (one process per request in FPM), no locking | per process; every public method holds a `threading.Lock` (`RLock` for the repository), so `increment()`, `record_attempt()` and `escalate()` stay atomic | a Python server keeps it alive across requests and shares it between threads (threaded WSGI servers, the ASGI adapter's `asyncio.to_thread()`); behind several worker processes use a shared store |
| `Resettable` | an interface a stage `implements` | an `abc.ABC` a stage subclasses; `InspectionPipeline.reset()` checks `isinstance()` against it | nominal as in PHP: a structural `runtime_checkable` Protocol would call any stage's unrelated `reset()` method |
| `Tripwire` settings | `public readonly` properties | read-only properties `ban`, `crawlers`, `ban_cross_site`; crawler parameters (`Tripwire`, `HoneypotRule`, `ProbeRule`, `TrustedBotRule`) typed `Iterable[TrustedBot]` with the runtime check kept | Python has no `readonly` |
| Stage descriptions naming Laravel | `rule_list`: "with the API or shieldon:ban"; `honeypot`: "(made by shieldon:honeypot generate)"; `cookie`: "Needs <x-shieldon::cookie-script /> in your layout"; `multi_session`: "Needs the session middleware to run before Shieldon's" | `rule_list`: "on the Rules page or in code (BanIp, AllowIp)"; `honeypot`: "(made by TrapGenerator and written by TrapFile)"; `cookie`: "Needs CookieFilter.script() in your layout"; `multi_session`: "Needs the session_id reader given to Shieldon's middleware" | the Python core has no Laravel commands, Blade components or session middleware; `getPipeline` answers these strings, and the contract marks `PipelineStage.description` `x-shieldon-ecosystem` (1.3.0) |
| `null` in messages | "Frequency limits must be at least 1 or null", "(null for good)" in the `BanRequest` and `HoneypotRule` ban messages | "None" in each ("at least 1 or None", "(None for good)") | the value a Python caller passes is `None` |
| `Component::stageId()` before the component is stored | `LogicException` | `RuntimeError` with the PHP message | no argument is at fault: the object is not stored yet |
| `Component::fromArray()` / `Condition::fromArray()` | a PHP array; `array_is_list()` for the conditions, `is_array()` for each | a `Mapping` (as `json.loads()` gives); the conditions a `list` or `tuple` (a `dict`, even with keys "0", "1", ..., is refused); a condition that is not a `Mapping` reads as empty, as PHP reads a non-array; `negate` must be a `bool`; a value's length counted in UTF-8 bytes (`surrogatepass`, so a lone surrogate counts and is not an error) | JSON objects arrive as dicts in Python; PHP's `[]` is both a list and a map |
| `InvalidComponent` | `$previous` | `__cause__`: `under()` keeps the condition's error as the cause, and an address that is not one keeps the `IpRange` error | Python's exception chaining |
| `BuiltinStages::CLASSES`, `isBuiltin()`, `PipelineEntry::$class` | class-name strings | the classes themselves (`type`); `is_builtin()` compares by identity, so a subclass of a built-in stage is an app stage, as PHP's `in_array()` of class names | Python has class objects; nothing loads a class by name (no dynamic imports) |
| `PipelineLayout` construction | a private constructor, built by `arrange()` | a public `__init__` taking what `arrange()` computed (it checks nothing, nor does PHP's); `entries`, `defaults`, `unknown` are tuples, `ids()` and `enabled()` return lists | Python has no private constructors |
| `PipelineLayout::rearranged()` | `list<mixed>` order and switches | `Sequence[object]`: anything but a `str` is refused as in PHP (an int, `False`) | same checks; ids are never numeric, so PHP's integer array keys never come into it |
| One string for a list of ids or conditions (`PipelineLayout.arrange()` / `rearranged()` order and switches, `Component` conditions; `ComponentRepository.only()` asks the same of its implementations) | refused by the `array` type | `TypeError` "The order / The stages switched on / The stages switched off / The conditions must be a list, not one string." | a `str` is a `Sequence` in Python and would read as one id per character |
| `PipelineLayout::overrides()` | `!==` on two bools | `!=`, so a switch given as 1 (the public constructor checks nothing) still compares as `True` | `is not` holds only between the `True` / `False` singletons |
| `Condition::HEADER_NAME` | the PCRE pattern string `'/^[A-Za-z0-9-]{1,64}\z/'` | a compiled `re.Pattern` of `[A-Za-z0-9-]{1,64}`, used with `fullmatch()` | Python's `re` takes no delimiters, and `\z` only from 3.14; `fullmatch()` anchors both ends as `^...\z` does |
| `dataclasses.replace()` on `Condition` / `Component` | none: a changed copy is `new self(...)`, which checks again | builds anew through the constructor, so every check runs again; `Condition`'s parsed range is not a constructor argument (`init=False`) | the frozen dataclasses' copy-with-changes |
| Exceptions with fields of their own (`PipelineRefused`, `InvalidComponent`, `InvalidLogo`, `EdgeSyncFailed`, `AlertFailed`, `ResponseTooLarge`) | `serialize()` keeps every property | `__reduce__()` rebuilds each from its own arguments, so a pickled one keeps its fields (`findings`, `field`, `problem`, `provider`, `channel`, `limit`) | Python pickles an exception from `args`, the message alone: `PipelineRefused` would read the message as findings, the others miss an argument |
| `Firewall::VERSION` | `'3.0.0'`, the PHP release | `shieldon._version.version()`, the Python package's release | each package names its own release |
| Adding seconds to a time (`TemporaryBans::ban()`, `AccessToken::fromResponse()`) | `modify('+N seconds')`: elapsed seconds, in the time's own zone | `Timestamp.plus()`: through UTC and back to the time's zone | Python adds a `timedelta` to an aware datetime on the wall clock, so a clock in a zone with daylight saving time would make a ban an hour longer or shorter across the change |
| `Firewall` / `RequestedBans` / `TemporaryBans` constructors | `Clock $clock = new SystemClock` in `Firewall` | `clock: Clock \| None = None` (the SystemClock) in `Firewall`; `RequestedBans` and `TemporaryBans` take a clock, as in PHP | a default argument is built once per process in Python, not per call |
| `ComponentStage`, `PipelineTrial`, `Firewall` | `final readonly class` with private promoted properties | plain `@final` classes with `__slots__`; `ComponentStage.component` a read-only property | Python has no `readonly`; the collaborators stay private |
| `TemporaryBansTest` "does not look the visitor up again" | a Mockery mock of `RuleRepository` that must receive neither `find` nor `save` | `unittest.mock.create_autospec(InMemoryRuleRepository)` and `assert_not_called()` | no Mockery in Python |
| `stdClass` as a plain stage in `PipelineLayoutTest` / `OrderJudgeTest` | `stdClass::class` | a module-level `Plain` class, listed under its `StageDescription.for_class()` id | Python's `object` would be listed as "builtins.object" |
| `Database` connection | a `PDO`; the driver from `PDO::ATTR_DRIVER_NAME`; `run()` returns the `PDOStatement`; `?` placeholders | any PEP 249 connection (`SqlConnection`): the dialect from the driver's module (`sqlite3`, `pymysql`/`MySQLdb`/`mysql.connector`/`mariadb`, `psycopg`/`psycopg2`/`pg8000`), or the `dialect=` argument; the SQL is written with `?` and turned into the driver's `paramstyle` (read from the most specific module of the connection's class that defines one, so `mysql.connector.connection` finds `mysql.connector.paramstyle`; `qmark` when none does) (`qmark`, `format`/`pyformat` with `%` doubled, `numeric`, `named`), or the `paramstyle=` argument; `run()` returns the row count, `rows()` / `column()` / `value()` read results; booleans are bound as 0 / 1 | Python has no PDO; the stores stay driver-neutral and stdlib-only |
| `Database` error mode | refuses a PDO without `ERRMODE_EXCEPTION` ("requires a connection that throws on errors") | refuses a connection in autocommit mode (`autocommit` / `autocommit_mode` true, mysqlclient's `get_autocommit()` true when `autocommit` is its setter method, or any `sqlite3.Connection`, subclasses included, with `autocommit=True` or `isolation_level=None`) | DB-API drivers always raise; what `Database` needs instead is to own the commits |
| `Database` transactions | statements autocommit outside a transaction; `atomically()` joins a transaction already open on the PDO (`inTransaction()`) | `Database` commits after each statement outside `atomically()`, and rolls back a statement that fails (or fails to commit) there, so a failed write never leaves the connection holding locks or, on PostgreSQL, in an aborted transaction (an error of the rollback itself is dropped so the statement's error is raised); `atomically()` nests by depth, opens its transaction before the callback runs (an explicit `BEGIN` on a `sqlite3` connection in legacy transaction control, which would otherwise open it only at the first write, as PDO's `beginTransaction()` does), commits once at the outermost level and rolls back on any exception; a transaction the caller opened on the raw connection is not seen, so the caller groups statements with `atomically()` (the PHP "joins a transaction the caller already opened" case does so); every statement holds an `RLock` | DB-API has no portable `inTransaction()`, and a Python process shares the connection between threads |
| `SqlCounterStore.increment()` on MySQL | the upsert with `LAST_INSERT_ID(expr)`, then `lastInsertId()` | the same upsert, then `SELECT LAST_INSERT_ID()`, both in one `atomically()` | DB-API has no portable `lastrowid` for `LAST_INSERT_ID(expr)`; the transaction keeps both on one connection state |
| MySQL and PostgreSQL | tested on MySQL 8.0 and PostgreSQL 17 when a DSN is set | as in PHP, the store contracts run on MySQL and PostgreSQL when `SHIELDON_TEST_{MYSQL,PGSQL}_DSN` (a URL; `_USER` / `_PASSWORD` override) is set and a driver is installed (PyMySQL, mysqlclient or MySQL Connector; psycopg or psycopg2), e.g. `SHIELDON_TEST_PGSQL_DSN=postgresql://... uv run --with psycopg pytest tests/storage/test_sql_stores.py`; an unconfigured dialect is left out of the parametrization rather than skipped; by default only SQLite runs, so the MySQL and PostgreSQL statements (upserts, `RETURNING`, `LAST_INSERT_ID`, the indexes a table lacks) are also checked as SQL on `tests/fakes/scripted_connection.py` | their drivers are not in the standard library, and the gate runs with the standard library only |
| `SettingValues` | anything `json_encode()` accepts (objects, `JsonSerializable`, ...) and PHP's arrays | only `None`, `bool`, `int`, finite `float`, `str`, `list`, and `dict` with `str` keys, by exact type, at most 32 levels deep; a `tuple`, a `dict` with other keys, `bytes`, NaN or infinity are refused with a `ValueError` naming the setting; JSON is written compact with `ensure_ascii=False`; text that is not valid UTF-8 (lone surrogates) is refused like PHP's malformed UTF-8; stored JSON with `NaN` / `Infinity` or nested deeper than PHP would decode reads as `None` | Python's `json` would write tuples as lists, stringify int keys and read `NaN`, and the value must read back as it was written |
| `LogEntry` invalid UTF-8 | `htmlspecialchars(ENT_QUOTES \| ENT_SUBSTITUTE)` then `htmlspecialchars_decode()` (deliberately not `mb_scrub()`) | text that cannot be UTF-8 (surrogateescape bytes or lone surrogates) has each invalid sequence replaced with U+FFFD as Python's decoder does (`errors="replace"`), then is cut at the byte limit without splitting a character | same result for ordinary invalid bytes; encoded surrogates and overlong forms may get a different number of U+FFFD |
| `LogEntry`, `EdgeSyncResult`, `EdgeSyncRecord` | `final readonly class` | frozen dataclasses (`slots=True`); `EdgeSyncResult.held` a `tuple` (or `None`), `excluded` a `dict` | Python has no `readonly` |
| `InMemoryLogRepository`, `InMemorySettingsRepository`, `InMemoryEdgeStateRepository`, `CacheCounterStore` | per request, no locking | every public method of the in-memory stores holds a `threading.Lock`; `CacheCounterStore` is as atomic as its cache (as PHP's PSR-16 store) | as for `InMemoryCounterStore` above |
| `Dashboard` | `final readonly class` with private promoted properties | `@final` frozen dataclass with public fields `rules`, `logs`, `clock`, `days` (checked to be 1 to 90) and `__call__` | the arch rule asks for frozen dataclasses; Python has no private fields |
| Hashed keys and pool members (`SqlCounterStore`, `CacheCounterStore`, `Pool`) | `hash('sha256', $string)` on PHP's bytes | `sha256` of `_php.utf8_bytes(text)`: UTF-8, the bytes `surrogateescape` kept given back as they were, and any other lone surrogate (which no request bytes decode to) as its own three bytes (`surrogatepass`) | PHP strings are bytes and always hash; a Python `str` may hold a lone surrogate that `surrogateescape` cannot encode |
| File-backed store | none: PHP has no file store; the PDO stores on `sqlite:/path` | none either: the file-backed stores are `SqlCounterStore` and the other `Sql*` stores on `sqlite3.connect(path)` (with `check_same_thread=False` to share it between threads) | SQLite already gives a file store locking and atomic upserts |
| `AlertThrottle` times | `DateTimeImmutable` from the counter keys in the clock's zone | `Timestamp.at(ts).astimezone(now.tzinfo)` | same instant and zone |
| Alert error log | `error_log()` (`AlertLog::report()`) | ERROR records on the `shieldon.alerts` logger (`alerts.alert_log.LOGGER`), same wording ("Shieldon could not send an alert through slack: ..."); with no logging configured, Python's last-resort handler writes them to stderr. `SendBanAlertsTest`'s `errorLogOf()` is `caplog` | Python's logging is the error log a library writes to |
| What the alerts catch | every `Throwable` (a channel's sender, a channel's factory, the throttle's store, the writer, the report closure, the HTTP client) | every `Exception`; `KeyboardInterrupt`, `SystemExit` and other `BaseException`s go through | they are not failures of a channel |
| Report closure | `Closure(Throwable, string): void` | any callable `(Exception, str) -> object` (`alerts.alert_log.Report`); the log line keeps PHP's "the report closure failed too" | |
| Class names in messages (`AlertLog::describe()`, `Psr18WebhookPoster` causes) | `ReflectionClass::getShortName()`; an anonymous class is "an exception" / no cause | `type(e).__name__`; a class whose name is empty (`type("", (RuntimeError,), {})`, how the tests stand for PHP's anonymous classes) is "an exception" / no cause | Python has no anonymous classes |
| `Secret` | `__debugInfo()` shows "[redacted]" to `var_dump()` / `print_r()`; `__serialize()` throws `LogicException` | `repr()` and `str()` show "[redacted]"; `__reduce_ex__()` raises `TypeError` with the PHP message, so `pickle` refuses it (and any sender holding one); `copy.copy()` / `deepcopy()` return the secret itself. The senders' `repr()` shows their secret as `Secret('[redacted]')` and the Telegram chat id and API base in clear | Python's printing and serialization hooks; pickling an unpicklable object is a `TypeError` in Python. Ported in stage 6 with the senders (its row says 4, from the dependency graph) |
| `AlertFailed` construction | private constructor, named constructors `invalidRequest()`, `unreachable()`, `status()` | public `AlertFailed(channel, message)`; the named constructors `invalid_request()`, `unreachable()`, `status()` word the message | Python has no private constructors |
| `AlertFailed::$channel` | `public readonly string` | a read-only property `channel` | Python has no `readonly` |
| URL parsing (`WebhookUrl`, `AlertFailed::secrets()`, the poster) | `parse_url()`; PSR-17 `createRequest()` refusing a URI it cannot parse | `urllib.parse.urlsplit()`, its lazily parsed `.port` read too: a URL it refuses (bad brackets, a port that is not a number or above 65535) "must be an https URL" in `WebhookUrl.assert_https()`, is "the request could not be built" in `UrllibWebhookPoster.post()`, and is redacted whole in `AlertFailed.status()` | stdlib; the URLs that matter (https with a host, without credentials) are read the same |
| `Psr18WebhookPoster` | a PSR-18 client and PSR-17 factories, all required | `UrllibWebhookPoster(client=None)`: any `HttpClient`; by default `UrllibClient(max_response_bytes=MAX_RESPONSE_BODY)`, 256 KiB rather than the client's 16 MiB, so a hostile endpoint cannot make the banned request read megabytes; a 2xx answer larger than that (no webhook sends one: Telegram's echo of a 4096-character message stays near 50 KiB) is "could not be reached (network error)" | the stdlib client is the default the port ships; PHP reads no 2xx body at all |
| Webhook JSON body | `json_encode()` with `JSON_UNESCAPED_SLASHES \| JSON_UNESCAPED_UNICODE \| JSON_INVALID_UTF8_SUBSTITUTE` | `json.dumps(separators=(",", ":"), ensure_ascii=False, allow_nan=False)`, every lone surrogate (text that was not UTF-8) replaced with U+FFFD, sent as UTF-8; NaN, infinity or a value JSON cannot hold is "the request could not be built", as PHP's encoding error | same bytes for valid text |
| Error answer of a webhook | read from the PSR-7 stream, at most `MAX_ERROR_BODY` (4096) bytes, chunk by chunk; an unreadable or failing stream gives no explanation | the first 4096 bytes of the body the `HttpClient` already read (bounded by its own `max_response_bytes`), decoded as UTF-8 with invalid bytes replaced by U+FFFD. `SendersTest`'s stream cases (not readable, failing, in pieces, stopping at the limit) are ported on bodies: an empty or blank body, whole bodies, and a body whose bytes past 4096 would change the answer | an `HttpResponse` holds bytes, not a stream; text holds no invalid bytes |
| The client's exception | dropped: `AlertFailed` has no previous exception | dropped: `AlertFailed` is raised outside the handler, so neither `__cause__` nor `__context__` holds the client's exception (which may quote the URL) | the context would print the URL in a traceback |
| `AlertFailed` explanation from JSON | `json_decode($body, true)`: an array, at most 512 deep | `json.loads()` with NaN and Infinity refused and 512 levels counted by `_php.nests_to()`; a body PHP would not decode is read as plain text, as in PHP; a JSON list holds no explanation | same results |
| `AlertComposer` time zone | `DateTimeZone` or any name `new DateTimeZone()` takes (IANA names in any case, "UTC", offsets such as "+08:00", abbreviations); `'UTC'` by default; times written with `T` | a `tzinfo` or a name: "UTC" in any case is `datetime.UTC` (the default, which needs no time zone database), any other name is read with `zoneinfo.ZoneInfo` (the system time zone database, or the `tzdata` package where there is none, as on Windows): those names are case-sensitive, and an offset is passed as `datetime.timezone(timedelta(hours=8))`; anything else is the same `InvalidAlertSetting` ("timezone"). Times are written with `%Z`, PHP's `T`, except that a `datetime.timezone` with no name of its own, which `%Z` calls "UTC+08:00", is written "+08:00" as PHP writes an offset zone (and the zero offset "UTC") | stdlib only; zone names in configuration are IANA names |
| `AlertComposer` messages | an array or a `Closure` returning one; `MESSAGES` a class constant | a `Mapping` or a callable returning one; `MESSAGES` a read-only mapping (`MappingProxyType`) | Python constants are not immutable otherwise |
| `Alert::$details` | `array<string, string>` | a read-only copy (`MappingProxyType`) of the mapping given, in order; tests compare `list(details.items())`, as Pest's `toBe()` compares order | frozen means immutable all the way down |
| `Alert` equality | objects compare by identity | a frozen dataclass compared by value and explicitly unhashable (`__hash__ = None`), since its details are a mapping, as `Visitor` | a generated `__hash__` would fail on the mapping |
| Senders' `payload()` | array shapes | `TypedDict`s (`SlackPayload`, `DiscordPayload`, `TelegramPayload`), `@final` as the alerts arch rule asks | typed JSON bodies |
| Discord links and line marks | PCRE without `/u`: `\s` and `\d` are ASCII | `re.ASCII` for the link pattern, `[0-9]` for digits | the same characters end a link |
| `AlertChannels` names | PHP array keys: a numeric string ("123", "-5") becomes an integer key, which `assertName()` refuses | a name must be a `str`; one that PHP would key as an integer (a decimal integer without "+", leading zeros or "-0", within 64 bits) is refused the same way, so one configuration works on both | parity of the configuration |
| `SendBanAlerts` construction | private constructor; `throttled()` / `unthrottled()` with `AlertWriter $writer = new AlertComposer` | a public `__init__` taking every argument (prefer the named constructors, which say whether a flood is held back); `writer=None` (tested with `is None`, so a falsy writer is kept) builds an `AlertComposer()` per call; one string for `kinds` is refused with `TypeError` "The alert kinds must be a list of kinds, not one string." | a default argument is built once per process in Python; a `str` is iterable and would read as one kind per letter |
| `SendBanAlerts::listeners()`, `DeferredAlerts::listeners()` | class-name strings to `[$this]` | the event classes to `[self]`, as `EventDispatcher` takes them | Python has class objects |
| `DeferredAlerts` | a list per PHP request; sent from `register_shutdown_function()` after `fastcgi_finish_request()` | the list guarded by a `threading.Lock` (`send()` takes and empties it at once); built per request and sent after the response (WSGI: once the response iterable is closed; ASGI: a background task) | a Python server keeps objects across requests and threads |
| `Psr18EdgeHttp` | a PSR-18 client and PSR-17 factories; the answer read from the PSR-7 stream, chunk by chunk, at most `MAX_BODY` (16 MiB), "cannot be read" when the stream fails | `UrllibEdgeHttp(client=None)`: any `HttpClient`, by default `UrllibClient(timeout=10, max_response_bytes=MAX_BODY)`; the body arrives whole as bytes, so the stream cases ("reads a stream a few bytes at a time", "an answer it cannot read") run against a loopback server sending a chunked answer and a cut-off one, which the client reports as a network error; a body longer than `MAX_BODY` is refused as in PHP ("gave an unexpected answer: an answer longer than 16777216 bytes."), from the default client too: `UrllibClient` stops reading past its limit and raises `ResponseTooLarge` (a `NetworkError` subclass, Python only), which `UrllibEdgeHttp` reports with that limit instead of as a network error | an `HttpClient` hands over bytes, not a stream |
| `Psr18EdgeHttp` request checks | the PSR-17 factory refuses a URI or header it cannot build | `invalid_request` for a URL whose port `urlsplit()` refuses, a header name that is not an RFC 7230 token or a value with a character other than HTAB, SP, visible ASCII and U+0080 and above (what Guzzle's PSR-7 accepts, its bytes from 0x80 read as characters), before the client is called | the same requests are refused, without PSR-17 |
| `EdgeResponse` | `final readonly class` (status, body, headers) | a frozen dataclass; `body` a `str` (the bytes decoded as UTF-8 with `surrogateescape`, so no byte is lost), `headers` a read-only mapping with lower-case names; compared by value and unhashable | `json.loads()` reads text; a body that is not UTF-8 is refused by `EdgeJson.decode()` as `json_decode()` refuses it |
| `EdgeJson` | `json_decode($body)` (objects as `stdClass`), `json_encode()` with `JSON_UNESCAPED_SLASHES` / `JSON_THROW_ON_ERROR` | `json.loads()` refusing NaN / Infinity, more than 512 levels and text that is not UTF-8; objects are `dict`s, lists `list`s; `items()` / `strings()` read a `dict` keyed "0", "1", ... as PHP reads such an array (`array_is_list()`); `encode()` is `json.dumps()` compact with `allow_nan=False`, which writes what `json_encode()` with `JSON_UNESCAPED_SLASHES` writes ("/" kept, non-ASCII as `\uXXXX`); a lone surrogate (text that was not UTF-8) is escaped where PHP throws | a `str` cannot hold invalid UTF-8 bytes; the drivers only encode their own JSON and the addresses they hold |
| Edge error log | `error_log()` (`EdgeLog::report()`) | ERROR records on the `shieldon.edge` logger (`edge.edge_log.LOGGER`), PHP's wording | as the alerts |
| What the edge code catches | every `Throwable` (a provider, a factory, the rule store, the report closure) | every `Exception`; `BaseException`s such as `KeyboardInterrupt` and `SystemExit` pass through | as the alerts |
| `EdgeSync` names | PHP array keys: a numeric string ("123") becomes an integer key, refused with "must not be empty or a number" | a name must be a non-empty `str`; a string PHP would key as an integer (`0`, `-5`, `123`, within 64 bits) is refused with the same message, "01", "+1" and longer numbers are taken | the same names pass and fail |
| `GoogleServiceAccount` signature | `openssl_sign(..., OPENSSL_ALGO_SHA256)` with the key OpenSSL reads (any PEM form it takes, encrypted keys with a passphrase) | `edge._rsa`: RSASSA-PKCS1-v1_5 SHA-256 in pure Python from an unencrypted PKCS #8 or PKCS #1 PEM key (Google's service-account keys are unencrypted PKCS #8); the key is checked for consistency (at least 512 bits, n = pq, e·d ≡ 1, the CRT values); signing uses the CRT on a message blinded with a fresh factor from `secrets`, and the signature is verified before it is returned; about 10 ms per JWT | the standard library has no RSA; the signatures equal OpenSSL's (deterministic PKCS #1 v1.5), checked against OpenSSL in the tests |
| `GoogleServiceAccount` signer | none: OpenSSL signs with the key file's private key | an optional keyword-only `signer: Callable[[bytes], bytes]` (Python only) that takes the JWT's signing input and returns its RS256 signature (the `cryptography` package, a KMS or HSM key, IAM's signBlob); with it the key file's `private_key` is neither required nor read, and its signature is sent as returned; without it, the built-in `edge._rsa` signer | the built-in signer is pure Python; the other I/O seams can be injected, so signing can be too |
| Access token lifetime | `expires_in` taken as given | `expires_in` capped at 100 years | a `datetime` cannot hold an arbitrarily far expiry; no token lives that long |
| `AzureWafPolicy` type parameter | `AzureWafPolicyType $type` | `policy_type` | `type` shadows the built-in |
| Edge waits | `usleep()` closure, `?Closure $pause` | `pause: Callable[[int], object] \| None` in milliseconds, `time.sleep()` by default | same seam |
| Secrets in edge drivers (`AwsSigV4`, `AwsWafIpSets`, `CloudflareIpList`, `GoogleServiceAccount`, `AzureClientCredentials`, `AccessToken`) | `#[SensitiveParameter]`, `Secret` against `var_dump()`, `__serialize()` throwing | kept in `Secret`s, whose `repr()` is "[redacted]" and which refuse to be pickled (so every driver holding one does); `RsaPrivateKey` likewise | Python has no `SensitiveParameter`; tracebacks show no locals by default |
| `PlainPhpEdgeTest` | `eval()`s the example of `docs/3.x/without-laravel.md` | `tests/test_plain_python_edge.py` holds the same script as a function, with the client swapped for one answering as Cloudflare; `docs/guide/edge-firewalls.md` shows it, and `tests/test_release.py` checks every import it makes | a docs page is not a module; executing Markdown would need a test-only extractor |
| `Actions/KeepOffEdge` and its test | stage 7 | ported in stage 8, with `Actions/UpdateSettings` and `Settings/*` (stage 4 rows left `todo` then) | the checklist allows `done` only on `done` dependencies |
| `Setting` patterns | a PCRE string (`'/^[a-z]...\z/'`) given to `preg_match()` | a compiled `re.Pattern` that is `search()`ed, so it anchors itself; the patterns Python keeps for `fullmatch()` (`ProbeCatalogue.GROUP_NAME`, `ProbePattern.SYNTAX`, `StageDescription.ANY_ID`) are wrapped in `\A(?:...)\Z`; `\S` (no `u` flag: any byte but ASCII white space) is written `[^\t\n\x0b\f\r ]`, and `\d` `[0-9]` | Python's `\S` and `\d` are Unicode-aware; the accepted values stay PHP's |
| `Setting` lists (`Strings`, `IpRanges`, `Names`) | a PHP list (`array_is_list()`) | a `list` or a `tuple`; a dict is refused as PHP refuses a map | Python has two sequence types for what PHP keeps in one array |
| `Setting` bools and ints | `filter_var(FILTER_VALIDATE_BOOL)` on a string; `is_int()` | the same words after PHP's `trim()`, case-insensitive (`1 true on yes` / `0 false off no` and the empty string); `bool` is refused as an int and an int as a bool (`type(x) is int`) | `bool` is a subclass of `int` in Python |
| `Settings` lookups | dotted keys through nested PHP arrays, lists included (`a.0`) | dotted keys through nested mappings only | a Python configuration keeps sections in dicts; no setting of the schema sits in a list |
| `Settings` values | PHP arrays are values: what `get()`, `section()` and `all()` return is a copy | `resolve()` copies the static configuration's dicts and lists, and `get()`, `section()`, `all()` and `strings()` return copies, so a caller cannot change the settings in force; other objects are shared as they are | Python dicts and lists are references |
| `UnreadableSecret` | private constructor, `sealedElsewhere()` / `noBox()` named constructors, `$previous` | the same classmethods (`sealed_elsewhere()`, `no_box()`, `for_key()`), a public `__init__(message, key)` for them, `previous` as `__cause__` | Python has no private constructors |
| `UpdateSettings` `$check` and `SettingsUpdated` | a `Closure(Settings, list<string>)`; the event holds two PHP lists | any callable `(Settings, list[str]) -> None`; the event holds two tuples, as every frozen event does | |
| `ArrangePipeline` result | `array{PipelineLayout, list<OrderFinding>}` | a `(layout, findings)` tuple | |
| `ReleaseTest` "suggests packages for classes that exist" | every class `composer.json` suggests exists | every `shieldon` import in the `python` blocks of `README.md` and `docs/guide/*.md` (parsed with `ast`) and every link to a file of the repository resolves; the README (PyPI's project page) links only absolutely, and `[project.urls]` point at this repository | the package has no optional dependencies to suggest; the docs are where a user meets class names |
| Middleware (Laravel's `FirewallMiddleware`, `ChallengeController`, `VerdictResponder`, `ReturnPath` and views) | a challenge route (`shieldon/challenge`) the middleware skips (`isChallengeForm()`), behind a `throttle` middleware; JSON answers for clients that expect JSON; translated Blade views with a contact URL; the session's CSRF token; `shieldon.inspected` / `shieldon.verdict` request attributes; `reinspected()` for a second look | the same flow without a router: the form posts to `Guard.challenge_path` (`/shieldon/challenge`) below the mount point, which the adapters recognise (POST, that path) and answer with `Guard.answer()` without inspecting it, so as in PHP an answer is never counted by the filters or the escalation nor logged as a blocked visit; the same statuses (403 challenge, 422 wrong answer, 303 back for a solved or a permanently banned visitor) and `ReturnPath` rules (a plain path from the root of at most 2,048 bytes, otherwise `/`); the body is read only for that POST, as a urlencoded form of at most 64 KiB; HTML answers only; English `DefaultPages` (the queue position, the reason only with `show_reason=True`, `</style` escaped as PHP does), replaceable through the `Pages` Protocol and `form_options`; no session or CSRF (the CAPTCHA tokens are single use and IP-bound); the verdict in `environ["shieldon.verdict"]` / `scope["state"]["shieldon.verdict"]`, whose presence also marks the request inspected; no `reinspected()` helper (`Firewall.inspect_with()` with that verdict does it); the adapters also take a function returning the Guard in force; refused WebSocket handshakes are closed before `accept` | Laravel is out of scope, and a framework-free middleware cannot add a route, a throttle or a session; a proxy rate limit takes the throttle's place, as `docs/guide/captcha.md` says |
| `VisitorFactory` peer without an address | PHP-FPM always sets REMOTE_ADDR | `trust_unix_socket=True` (off by default) trusts a peer with no address (REMOTE_ADDR empty or `unix:...`, ASGI `client` missing) as a proxy, and reads the forwarding header | nginx in front of gunicorn or uvicorn on a Unix socket is a common Python deployment, where the server sees no client address and every request would raise `ValueError` |
| `Settings` constructor | private | a keyword-only `_token` that only `resolve()` holds; any other call raises `TypeError` | Python has no private constructors, and nothing is checked on the way in |
| `Setting` `choices` | `list<string>` | a tuple; a single `str` raises `TypeError` | `tuple("abc")` would silently allow "a", "b" and "c" |

## Architecture rules

`tests/ArchTest.php` is ported rule by rule. A rule is ported in the first
stage that has code it applies to, and its status changes to `done` then.

| PHP `arch()` rule | Python rule in `tests/test_architecture.py` | Stage | Status |
| --- | --- | --- | --- |
| core stays framework-agnostic (no `Illuminate`, `Laravel`, `Symfony`, `Shieldon\Laravel`) | only stdlib imports; no web framework import; nothing outside `shieldon.middleware` imports `shieldon.middleware`; no dynamic imports (`importlib.import_module`, `__import__`) | 0 | done |
| nothing uses the removed 2.x code (`Shieldon\Firewall`) | none: the Python package never had 2.x code | - | n/a |
| core and laravel layers use strict types | `mypy --strict` over `src` and `tests` | 0 | done |
| contracts are interfaces | every class in `shieldon/contracts` is a `typing.Protocol` | 1 | done |
| rules and filters are final stages | classes in `shieldon/inspection/rules` and `shieldon/inspection/filters` are `@final` | 2 | done |
| filters are stages (except `Window`) / rules are stages (except `TrustedBot`, `Fragments`) | those classes subclass the `Stage` or `DescribedStage` Protocol explicitly | 2 | done |
| no debugging leftovers | no `print`, `breakpoint`, `pprint`, `pdb`, `ipdb` | 0 | done |
| Eloquent models stay inside the Laravel storage layer | none: Laravel is out of scope | - | n/a |
| storage implementations are final | classes in `shieldon/storage` are `@final` | 2 | done |
| the shared rule SQL stays inside the storage layers | `shieldon.storage.sql.rule_sql` is imported only from `shieldon/storage/sql` | 4 | done |
| actions are final invokable classes | classes in `shieldon/actions` are `@final` and define `__call__` | 2 | done |
| events are final readonly value objects | classes in `shieldon/events` are `@final` frozen dataclasses | 1 | done |
| actions depend only on Core and PSR interfaces | `shieldon/actions` imports only `shieldon` and pure stdlib (`typing`, `datetime`, `dataclasses`, `collections`, `enum`, `types`, `abc`, `functools`) | 2 | done |
| panel queries are final readonly and depend only on Core | classes in `shieldon/queries` are `@final` frozen dataclasses importing only `shieldon`, `datetime`, `dataclasses`, `typing` | 4 | done |
| the enums folder holds only enums | `shieldon/enums` defines only `Enum` subclasses | 0 | done |
| enums live only in the enums folder | no `Enum` subclass outside `shieldon/enums` | 0 | done |
| alert classes are final (`Alerts`, `Dispatch`) | classes in `shieldon/alerts` and `shieldon/dispatch` are `@final` | 1 | done |
| alerts depend only on Core, PSR interfaces and PHP | `shieldon/alerts` and `shieldon/dispatch` import only `shieldon` and stdlib (the stage 0 rule), and no network module (`socket`, `http`, `urllib` but `urllib.parse`, `ssl`, `asyncio`, ...): network I/O only through the `HttpClient` / `WebhookPoster` contracts | 1 | done |
| edge classes are final | classes in `shieldon/edge` are `@final` | 1 | done |
| edge classes depend only on Core, PSR interfaces and PHP | `shieldon/edge` imports only `shieldon` and stdlib, and no network module: network I/O only through the `EdgeHttp` contract | 1 | done |

Python-only rules (stage 0, done): every package directory has an
`__init__.py`; no `random` import (CSPRNG only, via `secrets`); no
`# pragma: no cover` without `-- platform: <reason>`. Stage P1a adds: nothing but `shieldon.panel` and `shieldon.cli`
imports `shieldon.panel` (the core never needs the panel); stage P1c adds
`shieldon.config`, which builds the panel from the configuration.

## Checklist

Status per PHP file: `todo`, `partial`, `done`, or `n/a` (no Python
counterpart, with the reason). Stage is where the file is ported; see
[Stage plan](#stage-plan) for how it is computed.

### Source: `src/Core`

| PHP file | Python target | Stage | Status |
| --- | --- | --- | --- |
| `src/Core/Access/Permissions.php` | `src/shieldon/access/permissions.py` | 1 | done |
| `src/Core/Actions/AllowIp.php` | `src/shieldon/actions/allow_ip.py` | 4 | done |
| `src/Core/Actions/ArrangePipeline.php` | `src/shieldon/actions/arrange_pipeline.py` | 4 | done |
| `src/Core/Actions/BanIp.php` | `src/shieldon/actions/ban_ip.py` | 2 | done |
| `src/Core/Actions/KeepOffEdge.php` | `src/shieldon/actions/keep_off_edge.py` | 7 | done |
| `src/Core/Actions/PruneExpired.php` | `src/shieldon/actions/prune_expired.py` | 4 | done |
| `src/Core/Actions/ResetCounters.php` | `src/shieldon/actions/reset_counters.py` | 4 | done |
| `src/Core/Actions/ResolveChallenge.php` | `src/shieldon/actions/resolve_challenge.py` | 5 | done |
| `src/Core/Actions/RevokeAllow.php` | `src/shieldon/actions/revoke_allow.py` | 4 | done |
| `src/Core/Actions/SyncEdge.php` | `src/shieldon/actions/sync_edge.py` | 7 | done |
| `src/Core/Actions/UnbanIp.php` | `src/shieldon/actions/unban_ip.py` | 4 | done |
| `src/Core/Actions/UpdateSettings.php` | `src/shieldon/actions/update_settings.py` | 4 | done |
| `src/Core/Alerts/Alert.php` | `src/shieldon/alerts/alert.py` | 6 | done |
| `src/Core/Alerts/AlertChannels.php` | `src/shieldon/alerts/alert_channels.py` | 6 | done |
| `src/Core/Alerts/AlertComposer.php` | `src/shieldon/alerts/alert_composer.py` | 6 | done |
| `src/Core/Alerts/AlertFailed.php` | `src/shieldon/alerts/alert_failed.py` | 6 | done |
| `src/Core/Alerts/AlertLog.php` | `src/shieldon/alerts/alert_log.py` | 6 | done |
| `src/Core/Alerts/AlertThrottle.php` | `src/shieldon/alerts/alert_throttle.py` | 4 | done |
| `src/Core/Alerts/DeferredAlerts.php` | `src/shieldon/alerts/deferred_alerts.py` | 6 | done |
| `src/Core/Alerts/DiscordWebhookSender.php` | `src/shieldon/alerts/discord_webhook_sender.py` | 6 | done |
| `src/Core/Alerts/InvalidAlertSetting.php` | `src/shieldon/alerts/invalid_alert_setting.py` | 4 | done |
| `src/Core/Alerts/Psr18WebhookPoster.php` | `src/shieldon/alerts/urllib_webhook_poster.py` | 6 | done |
| `src/Core/Alerts/Secret.php` | `src/shieldon/alerts/secret.py` | 4 | done |
| `src/Core/Alerts/SendBanAlerts.php` | `src/shieldon/alerts/send_ban_alerts.py` | 6 | done |
| `src/Core/Alerts/SlackWebhookSender.php` | `src/shieldon/alerts/slack_webhook_sender.py` | 6 | done |
| `src/Core/Alerts/Suppressed.php` | `src/shieldon/alerts/suppressed.py` | 4 | done |
| `src/Core/Alerts/TelegramBotSender.php` | `src/shieldon/alerts/telegram_bot_sender.py` | 6 | done |
| `src/Core/Alerts/ThrottleDecision.php` | `src/shieldon/alerts/throttle_decision.py` | 4 | done |
| `src/Core/Alerts/Truncate.php` | `src/shieldon/alerts/truncate.py` | 4 | done |
| `src/Core/Alerts/WebhookUrl.php` | `src/shieldon/alerts/webhook_url.py` | 6 | done |
| `src/Core/Auth/Base32.php` | `src/shieldon/auth/base32.py` | 1 | done |
| `src/Core/Auth/RecoveryCodes.php` | `src/shieldon/auth/recovery_codes.py` | 1 | done |
| `src/Core/Auth/Totp.php` | `src/shieldon/auth/totp.py` | 1 | done |
| `src/Core/Branding/InvalidLogo.php` | `src/shieldon/branding/invalid_logo.py` | 1 | done |
| `src/Core/Branding/Logo.php` | `src/shieldon/branding/logo.py` | 1 | done |
| `src/Core/Captcha/CaptchaInterface.php` | `src/shieldon/captcha/captcha_interface.py` | 5 | done |
| `src/Core/Captcha/FormOptions.php` | `src/shieldon/captcha/form_options.py` | 5 | done |
| `src/Core/Captcha/HasStyles.php` | `src/shieldon/captcha/has_styles.py` | 5 | done |
| `src/Core/Captcha/Html.php` | `src/shieldon/captcha/html.py` | 5 | done |
| `src/Core/Captcha/ImageCaptcha.php` | `src/shieldon/captcha/image_captcha.py` | 5 | done |
| `src/Core/Captcha/ProofOfWorkCaptcha.php` | `src/shieldon/captcha/proof_of_work_captcha.py` | 5 | done |
| `src/Core/Captcha/Psr18FormPoster.php` | `src/shieldon/captcha/urllib_form_poster.py` | 5 | done |
| `src/Core/Captcha/ReCaptcha.php` | `src/shieldon/captcha/re_captcha.py` | 5 | done |
| `src/Core/Captcha/ReCaptchaV3.php` | `src/shieldon/captcha/re_captcha_v3.py` | 5 | done |
| `src/Core/Captcha/SiteVerification.php` | `src/shieldon/captcha/site_verification.py` | 5 | done |
| `src/Core/Captcha/SliderCaptcha.php` | `src/shieldon/captcha/slider_captcha.py` | 5 | done |
| `src/Core/Captcha/Turnstile.php` | `src/shieldon/captcha/turnstile.py` | 5 | done |
| `src/Core/Captcha/scripts/challenge-form.js` | `src/shieldon/captcha/scripts/challenge-form.js` (package data) | 5 | done |
| `src/Core/Captcha/scripts/inline.js` | `src/shieldon/captcha/scripts/inline.js` (package data) | 5 | done |
| `src/Core/Captcha/scripts/proof-of-work.js` | `src/shieldon/captcha/scripts/proof-of-work.js` (package data) | 5 | done |
| `src/Core/Captcha/scripts/slider.js` | `src/shieldon/captcha/scripts/slider.js` (package data) | 5 | done |
| `src/Core/Captcha/styles/slider.css` | `src/shieldon/captcha/styles/slider.css` (package data) | 5 | done |
| `src/Core/Clock/FrozenClock.php` | `src/shieldon/clock/frozen_clock.py` | 1 | done |
| `src/Core/Clock/SystemClock.php` | `src/shieldon/clock/system_clock.py` | 1 | done |
| `src/Core/Clock/Timestamp.php` | `src/shieldon/clock/timestamp.py` | 1 | done |
| `src/Core/Components/Component.php` | `src/shieldon/components/component.py` | 3 | done |
| `src/Core/Components/ComponentStage.php` | `src/shieldon/components/component_stage.py` | 3 | done |
| `src/Core/Components/Condition.php` | `src/shieldon/components/condition.py` | 3 | done |
| `src/Core/Components/Glob.php` | `src/shieldon/components/glob.py` | 2 | done |
| `src/Core/Components/InvalidComponent.php` | `src/shieldon/components/invalid_component.py` | 3 | done |
| `src/Core/Contracts/AlertSender.php` | `src/shieldon/contracts/alert_sender.py` | 6 | done |
| `src/Core/Contracts/AlertWriter.php` | `src/shieldon/contracts/alert_writer.py` | 6 | done |
| `src/Core/Contracts/AppRoutes.php` | `src/shieldon/contracts/app_routes.py` | 1 | done |
| `src/Core/Contracts/Clock.php` | `src/shieldon/contracts/clock.py` | 1 | done |
| `src/Core/Contracts/ComponentRepository.php` | `src/shieldon/contracts/component_repository.py` | 3 | done |
| `src/Core/Contracts/CounterStore.php` | `src/shieldon/contracts/counter_store.py` | 1 | done |
| `src/Core/Contracts/EdgeBlocklist.php` | `src/shieldon/contracts/edge_blocklist.py` | 4 | done |
| `src/Core/Contracts/EdgeHttp.php` | `src/shieldon/contracts/edge_http.py` | 7 | done |
| `src/Core/Contracts/EdgeStateRepository.php` | `src/shieldon/contracts/edge_state_repository.py` | 4 | done |
| `src/Core/Contracts/FormPoster.php` | `src/shieldon/contracts/form_poster.py` | 1 | done |
| `src/Core/Contracts/HostnameResolver.php` | `src/shieldon/contracts/hostname_resolver.py` | 1 | done |
| `src/Core/Contracts/LogRepository.php` | `src/shieldon/contracts/log_repository.py` | 4 | done |
| `src/Core/Contracts/RuleRepository.php` | `src/shieldon/contracts/rule_repository.py` | 1 | done |
| `src/Core/Contracts/SecretBox.php` | `src/shieldon/contracts/secret_box.py` | 4 | done |
| `src/Core/Contracts/SettingsRepository.php` | `src/shieldon/contracts/settings_repository.py` | 1 | done |
| `src/Core/Contracts/WebhookPoster.php` | `src/shieldon/contracts/webhook_poster.py` | 6 | done |
| `src/Core/Dispatch/EventDispatcher.php` | `src/shieldon/dispatch/event_dispatcher.py` | 1 | done |
| `src/Core/Dns/CachedResolver.php` | `src/shieldon/dns/cached_resolver.py` | 1 | done |
| `src/Core/Dns/ForwardConfirmation.php` | `src/shieldon/dns/forward_confirmation.py` | 1 | done |
| `src/Core/Dns/SystemResolver.php` | `src/shieldon/dns/system_resolver.py` | 1 | done |
| `src/Core/Edge/AccessToken.php` | `src/shieldon/edge/access_token.py` | 7 | done |
| `src/Core/Edge/AwsSigV4.php` | `src/shieldon/edge/aws_sig_v4.py` | 7 | done |
| `src/Core/Edge/AwsWafIpSets.php` | `src/shieldon/edge/aws_waf_ip_sets.py` | 7 | done |
| `src/Core/Edge/AzureClientCredentials.php` | `src/shieldon/edge/azure_client_credentials.py` | 7 | done |
| `src/Core/Edge/AzureWafPolicy.php` | `src/shieldon/edge/azure_waf_policy.py` | 7 | done |
| `src/Core/Edge/CloudflareIpList.php` | `src/shieldon/edge/cloudflare_ip_list.py` | 7 | done |
| `src/Core/Edge/DesiredBlocklist.php` | `src/shieldon/edge/desired_blocklist.py` | 4 | done |
| `src/Core/Edge/DesiredSet.php` | `src/shieldon/edge/desired_set.py` | 4 | done |
| `src/Core/Edge/EdgeEntry.php` | `src/shieldon/edge/edge_entry.py` | 1 | done |
| `src/Core/Edge/EdgeJson.php` | `src/shieldon/edge/edge_json.py` | 7 | done |
| `src/Core/Edge/EdgeLog.php` | `src/shieldon/edge/edge_log.py` | 7 | done |
| `src/Core/Edge/EdgeProviders.php` | `src/shieldon/edge/edge_providers.py` | 7 | done |
| `src/Core/Edge/EdgeResponse.php` | `src/shieldon/edge/edge_response.py` | 7 | done |
| `src/Core/Edge/EdgeSafety.php` | `src/shieldon/edge/edge_safety.py` | 1 | done |
| `src/Core/Edge/EdgeSet.php` | `src/shieldon/edge/edge_set.py` | 4 | done |
| `src/Core/Edge/EdgeSync.php` | `src/shieldon/edge/edge_sync.py` | 7 | done |
| `src/Core/Edge/EdgeSyncFailed.php` | `src/shieldon/edge/edge_sync_failed.py` | 4 | done |
| `src/Core/Edge/EdgeSyncRecord.php` | `src/shieldon/edge/edge_sync_record.py` | 4 | done |
| `src/Core/Edge/EdgeSyncResult.php` | `src/shieldon/edge/edge_sync_result.py` | 4 | done |
| `src/Core/Edge/GoogleAddressGroups.php` | `src/shieldon/edge/google_address_groups.py` | 7 | done |
| `src/Core/Edge/GoogleServiceAccount.php` | `src/shieldon/edge/google_service_account.py` | 7 | done |
| `src/Core/Edge/InvalidEdgeSetting.php` | `src/shieldon/edge/invalid_edge_setting.py` | 1 | done |
| `src/Core/Edge/Psr18EdgeHttp.php` | `src/shieldon/edge/urllib_edge_http.py` | 7 | done |
| `src/Core/Enums/AccessAction.php` | `src/shieldon/enums/access_action.py` | 1 | done |
| `src/Core/Enums/AccessResource.php` | `src/shieldon/enums/access_resource.py` | 1 | done |
| `src/Core/Enums/Action.php` | `src/shieldon/enums/action.py` | 1 | done |
| `src/Core/Enums/AlertKind.php` | `src/shieldon/enums/alert_kind.py` | 1 | done |
| `src/Core/Enums/AwsWafScope.php` | `src/shieldon/enums/aws_waf_scope.py` | 1 | done |
| `src/Core/Enums/AzureMatchVariable.php` | `src/shieldon/enums/azure_match_variable.py` | 1 | done |
| `src/Core/Enums/AzureWafPolicyType.php` | `src/shieldon/enums/azure_waf_policy_type.py` | 1 | done |
| `src/Core/Enums/ChallengeOutcome.php` | `src/shieldon/enums/challenge_outcome.py` | 1 | done |
| `src/Core/Enums/ComponentAction.php` | `src/shieldon/enums/component_action.py` | 1 | done |
| `src/Core/Enums/ComponentMatch.php` | `src/shieldon/enums/component_match.py` | 1 | done |
| `src/Core/Enums/ConditionField.php` | `src/shieldon/enums/condition_field.py` | 1 | done |
| `src/Core/Enums/ConditionOperator.php` | `src/shieldon/enums/condition_operator.py` | 1 | done |
| `src/Core/Enums/Dialect.php` | `src/shieldon/enums/dialect.py` | 1 | done |
| `src/Core/Enums/EdgeExclusion.php` | `src/shieldon/enums/edge_exclusion.py` | 1 | done |
| `src/Core/Enums/FindingSeverity.php` | `src/shieldon/enums/finding_severity.py` | 1 | done |
| `src/Core/Enums/IpFamily.php` | `src/shieldon/enums/ip_family.py` | 1 | done |
| `src/Core/Enums/LogoFormat.php` | `src/shieldon/enums/logo_format.py` | 1 | done |
| `src/Core/Enums/LogoProblem.php` | `src/shieldon/enums/logo_problem.py` | 1 | done |
| `src/Core/Enums/OrderProblem.php` | `src/shieldon/enums/order_problem.py` | 1 | done |
| `src/Core/Enums/Reason.php` | `src/shieldon/enums/reason.py` | 1 | done |
| `src/Core/Enums/Role.php` | `src/shieldon/enums/role.py` | 1 | done |
| `src/Core/Enums/RuleType.php` | `src/shieldon/enums/rule_type.py` | 1 | done |
| `src/Core/Enums/SettingType.php` | `src/shieldon/enums/setting_type.py` | 1 | done |
| `src/Core/Enums/StageCost.php` | `src/shieldon/enums/stage_cost.py` | 1 | done |
| `src/Core/Enums/StageKind.php` | `src/shieldon/enums/stage_kind.py` | 1 | done |
| `src/Core/Enums/StageSource.php` | `src/shieldon/enums/stage_source.py` | 1 | done |
| `src/Core/Enums/TrialOutcome.php` | `src/shieldon/enums/trial_outcome.py` | 1 | done |
| `src/Core/Enums/TrustedEdge.php` | `src/shieldon/enums/trusted_edge.py` | 1 | done |
| `src/Core/Events/AllowRevoked.php` | `src/shieldon/events/allow_revoked.py` | 1 | done |
| `src/Core/Events/BanEscalated.php` | `src/shieldon/events/ban_escalated.py` | 1 | done |
| `src/Core/Events/CaptchaPassed.php` | `src/shieldon/events/captcha_passed.py` | 1 | done |
| `src/Core/Events/CountersReset.php` | `src/shieldon/events/counters_reset.py` | 1 | done |
| `src/Core/Events/EdgeSynced.php` | `src/shieldon/events/edge_synced.py` | 7 | done |
| `src/Core/Events/ExpiredPruned.php` | `src/shieldon/events/expired_pruned.py` | 1 | done |
| `src/Core/Events/IpAllowed.php` | `src/shieldon/events/ip_allowed.py` | 1 | done |
| `src/Core/Events/IpBanned.php` | `src/shieldon/events/ip_banned.py` | 1 | done |
| `src/Core/Events/IpUnbanned.php` | `src/shieldon/events/ip_unbanned.py` | 1 | done |
| `src/Core/Events/SettingsUpdated.php` | `src/shieldon/events/settings_updated.py` | 1 | done |
| `src/Core/Events/VisitorBlocked.php` | `src/shieldon/events/visitor_blocked.py` | 3 | done |
| `src/Core/Firewall.php` | `src/shieldon/firewall.py` | 3 | done |
| `src/Core/Honeypot/InvalidTrapFile.php` | `src/shieldon/honeypot/invalid_trap_file.py` | 2 | done |
| `src/Core/Honeypot/Trap.php` | `src/shieldon/honeypot/trap.py` | 2 | done |
| `src/Core/Honeypot/TrapFile.php` | `src/shieldon/honeypot/trap_file.py` | 2 | done |
| `src/Core/Honeypot/TrapGenerator.php` | `src/shieldon/honeypot/trap_generator.py` | 2 | done |
| `src/Core/Honeypot/TrapSet.php` | `src/shieldon/honeypot/trap_set.py` | 2 | done |
| `src/Core/Http/EdgeRanges/aws.php` | `src/shieldon/http/ranges/aws.json` (package data) | 1 | done |
| `src/Core/Http/EdgeRanges/azure.php` | `src/shieldon/http/ranges/azure.json` (package data) | 1 | done |
| `src/Core/Http/EdgeRanges/cloudflare.php` | `src/shieldon/http/ranges/cloudflare.json` (package data) | 1 | done |
| `src/Core/Http/EdgeRanges/google.php` | `src/shieldon/http/ranges/google.json` (package data) | 1 | done |
| `src/Core/Http/EdgeRanges.php` | `src/shieldon/http/edge_ranges.py` | 1 | done |
| `src/Core/Http/ProxyRanges.php` | `src/shieldon/http/proxy_ranges.py` | 1 | done |
| `src/Core/Http/RequestPath.php` | `src/shieldon/http/request_path.py` | 1 | done |
| `src/Core/Http/VisitorFactory.php` | `src/shieldon/http/visitor_factory.py` | 1 | done |
| `src/Core/Inspection/BanRequest.php` | `src/shieldon/inspection/ban_request.py` | 2 | done |
| `src/Core/Inspection/DescribedStage.php` | `src/shieldon/inspection/described_stage.py` | 2 | done |
| `src/Core/Inspection/Filters/CookieFilter.php` | `src/shieldon/inspection/filters/cookie_filter.py` | 2 | done |
| `src/Core/Inspection/Filters/FrequencyFilter.php` | `src/shieldon/inspection/filters/frequency_filter.py` | 2 | done |
| `src/Core/Inspection/Filters/MultiSessionFilter.php` | `src/shieldon/inspection/filters/multi_session_filter.py` | 2 | done |
| `src/Core/Inspection/Filters/RefererFilter.php` | `src/shieldon/inspection/filters/referer_filter.py` | 2 | done |
| `src/Core/Inspection/Filters/SessionLimitFilter.php` | `src/shieldon/inspection/filters/session_limit_filter.py` | 2 | done |
| `src/Core/Inspection/Filters/Window.php` | `src/shieldon/inspection/filters/window.py` | 2 | done |
| `src/Core/Inspection/InspectionPipeline.php` | `src/shieldon/inspection/inspection_pipeline.py` | 2 | done |
| `src/Core/Inspection/Resettable.php` | `src/shieldon/inspection/resettable.py` | 2 | done |
| `src/Core/Inspection/Rules/Fragments.php` | `src/shieldon/inspection/rules/fragments.py` | 2 | done |
| `src/Core/Inspection/Rules/HeaderRule.php` | `src/shieldon/inspection/rules/header_rule.py` | 2 | done |
| `src/Core/Inspection/Rules/HoneypotRule.php` | `src/shieldon/inspection/rules/honeypot_rule.py` | 2 | done |
| `src/Core/Inspection/Rules/IpRule.php` | `src/shieldon/inspection/rules/ip_rule.py` | 2 | done |
| `src/Core/Inspection/Rules/ProbeRule.php` | `src/shieldon/inspection/rules/probe_rule.py` | 2 | done |
| `src/Core/Inspection/Rules/RdnsRule.php` | `src/shieldon/inspection/rules/rdns_rule.py` | 2 | done |
| `src/Core/Inspection/Rules/RuleListRule.php` | `src/shieldon/inspection/rules/rule_list_rule.py` | 2 | done |
| `src/Core/Inspection/Rules/TrustedBot.php` | `src/shieldon/inspection/rules/trusted_bot.py` | 2 | done |
| `src/Core/Inspection/Rules/TrustedBotRule.php` | `src/shieldon/inspection/rules/trusted_bot_rule.py` | 2 | done |
| `src/Core/Inspection/Rules/UserAgentRule.php` | `src/shieldon/inspection/rules/user_agent_rule.py` | 2 | done |
| `src/Core/Inspection/Stage.php` | `src/shieldon/inspection/stage.py` | 2 | done |
| `src/Core/Inspection/StageDescription.php` | `src/shieldon/inspection/stage_description.py` | 2 | done |
| `src/Core/Inspection/Tripwire.php` | `src/shieldon/inspection/tripwire.py` | 2 | done |
| `src/Core/Inspection/Verdict.php` | `src/shieldon/inspection/verdict.py` | 2 | done |
| `src/Core/Inspection/Visitor.php` | `src/shieldon/inspection/visitor.py` | 1 | done |
| `src/Core/Logs/LogEntry.php` | `src/shieldon/logs/log_entry.py` | 4 | done |
| `src/Core/Logs/LogQuery.php` | `src/shieldon/logs/log_query.py` | 4 | done |
| `src/Core/Net/Hostname.php` | `src/shieldon/net/hostname.py` | 1 | done |
| `src/Core/Net/IpAddress.php` | `src/shieldon/net/ip_address.py` | 1 | done |
| `src/Core/Net/IpRange.php` | `src/shieldon/net/ip_range.py` | 1 | done |
| `src/Core/Net/IpSet.php` | `src/shieldon/net/ip_set.py` | 1 | done |
| `src/Core/Pipeline/BuiltinStages.php` | `src/shieldon/pipeline/builtin_stages.py` | 3 | done |
| `src/Core/Pipeline/OrderFinding.php` | `src/shieldon/pipeline/order_finding.py` | 3 | done |
| `src/Core/Pipeline/OrderJudge.php` | `src/shieldon/pipeline/order_judge.py` | 3 | done |
| `src/Core/Pipeline/PipelineEntry.php` | `src/shieldon/pipeline/pipeline_entry.py` | 3 | done |
| `src/Core/Pipeline/PipelineLayout.php` | `src/shieldon/pipeline/pipeline_layout.py` | 3 | done |
| `src/Core/Pipeline/PipelineRefused.php` | `src/shieldon/pipeline/pipeline_refused.py` | 3 | done |
| `src/Core/Pipeline/PipelineTrial.php` | `src/shieldon/pipeline/pipeline_trial.py` | 3 | done |
| `src/Core/Pipeline/TrialStep.php` | `src/shieldon/pipeline/trial_step.py` | 3 | done |
| `src/Core/Probes/DefaultCatalogue.php` | `src/shieldon/probes/default_catalogue.py` | 2 | done |
| `src/Core/Probes/InvalidProbePattern.php` | `src/shieldon/probes/invalid_probe_pattern.py` | 2 | done |
| `src/Core/Probes/ProbeCatalogue.php` | `src/shieldon/probes/probe_catalogue.py` | 2 | done |
| `src/Core/Probes/ProbeMatch.php` | `src/shieldon/probes/probe_match.py` | 2 | done |
| `src/Core/Probes/ProbePattern.php` | `src/shieldon/probes/probe_pattern.py` | 2 | done |
| `src/Core/Probes/StaticAppRoutes.php` | `src/shieldon/probes/static_app_routes.py` | 2 | done |
| `src/Core/Queries/DailyCount.php` | `src/shieldon/queries/daily_count.py` | 4 | done |
| `src/Core/Queries/Dashboard.php` | `src/shieldon/queries/dashboard.py` | 4 | done |
| `src/Core/Queries/DashboardStats.php` | `src/shieldon/queries/dashboard_stats.py` | 4 | done |
| `src/Core/Rules/Escalation.php` | `src/shieldon/rules/escalation.py` | 2 | done |
| `src/Core/Rules/RequestedBans.php` | `src/shieldon/rules/requested_bans.py` | 3 | done |
| `src/Core/Rules/Rule.php` | `src/shieldon/rules/rule.py` | 1 | done |
| `src/Core/Rules/TemporaryBans.php` | `src/shieldon/rules/temporary_bans.py` | 3 | done |
| `src/Core/Settings/InvalidSetting.php` | `src/shieldon/settings/invalid_setting.py` | 4 | done |
| `src/Core/Settings/Setting.php` | `src/shieldon/settings/setting.py` | 4 | done |
| `src/Core/Settings/Settings.php` | `src/shieldon/settings/settings.py` | 4 | done |
| `src/Core/Settings/SettingsSchema.php` | `src/shieldon/settings/settings_schema.py` | 4 | done |
| `src/Core/Settings/UnreadableSecret.php` | `src/shieldon/settings/unreadable_secret.py` | 4 | done |
| `src/Core/Storage/EdgeStateValues.php` | `src/shieldon/storage/edge_state_values.py` | 4 | done |
| `src/Core/Storage/InMemoryCounterStore.php` | `src/shieldon/storage/in_memory_counter_store.py` | 2 | done |
| `src/Core/Storage/InMemoryEdgeStateRepository.php` | `src/shieldon/storage/in_memory_edge_state_repository.py` | 4 | done |
| `src/Core/Storage/InMemoryLogRepository.php` | `src/shieldon/storage/in_memory_log_repository.py` | 4 | done |
| `src/Core/Storage/InMemoryRuleRepository.php` | `src/shieldon/storage/in_memory_rule_repository.py` | 2 | done |
| `src/Core/Storage/InMemorySettingsRepository.php` | `src/shieldon/storage/in_memory_settings_repository.py` | 4 | done |
| `src/Core/Storage/Paging.php` | `src/shieldon/storage/paging.py` | 2 | done |
| `src/Core/Storage/Pdo/Database.php` | `src/shieldon/storage/sql/database.py` | 4 | done |
| `src/Core/Storage/Pdo/PdoCounterStore.php` | `src/shieldon/storage/sql/sql_counter_store.py` | 4 | done |
| `src/Core/Storage/Pdo/PdoEdgeStateRepository.php` | `src/shieldon/storage/sql/sql_edge_state_repository.py` | 4 | done |
| `src/Core/Storage/Pdo/PdoLogRepository.php` | `src/shieldon/storage/sql/sql_log_repository.py` | 4 | done |
| `src/Core/Storage/Pdo/PdoRuleRepository.php` | `src/shieldon/storage/sql/sql_rule_repository.py` | 4 | done |
| `src/Core/Storage/Pdo/PdoSchema.php` | `src/shieldon/storage/sql/sql_schema.py` | 4 | done |
| `src/Core/Storage/Pdo/PdoSettingsRepository.php` | `src/shieldon/storage/sql/sql_settings_repository.py` | 4 | done |
| `src/Core/Storage/Pdo/RuleSql.php` | `src/shieldon/storage/sql/rule_sql.py` | 4 | done |
| `src/Core/Storage/Pool.php` | `src/shieldon/storage/pool.py` | 2 | done |
| `src/Core/Storage/SettingValues.php` | `src/shieldon/storage/setting_values.py` | 4 | done |
| `src/Core/Storage/SimpleCache/SimpleCacheCounterStore.php` | `src/shieldon/storage/cache/cache_counter_store.py` | 4 | done |

### Tests: `tests/Core`, `tests/Contracts`, `tests/ArchTest.php`

| PHP file | Python target | Stage | Status |
| --- | --- | --- | --- |
| `tests/ArchTest.php` | `tests/test_architecture.py` | 0 | done (rule by rule in [Architecture rules](#architecture-rules); the two Laravel-only and 2.x-only rules are `n/a`) |
| `tests/Pest.php` | `pyproject.toml` `[tool.pytest.ini_options]` + `tests/conftest.py` when needed | 0 | n/a (Pest bootstrap: the contract files it requires are plain imports in Python) |
| `tests/Contracts/CounterStoreContract.php` | `tests/contracts/counter_store_contract.py` | 4 | done |
| `tests/Contracts/EdgeStateRepositoryContract.php` | `tests/contracts/edge_state_repository_contract.py` | 4 | done |
| `tests/Contracts/LogRepositoryContract.php` | `tests/contracts/log_repository_contract.py` | 4 | done |
| `tests/Contracts/RuleRepositoryContract.php` | `tests/contracts/rule_repository_contract.py` | 4 | done |
| `tests/Contracts/SettingsRepositoryContract.php` | `tests/contracts/settings_repository_contract.py` | 4 | done |
| `tests/Core/Access/PermissionsTest.php` | `tests/access/test_permissions.py` | 1 | done |
| `tests/Core/Actions/AllowIpTest.php` | `tests/actions/test_allow_ip.py` | 4 | done |
| `tests/Core/Actions/ArrangePipelineTest.php` | `tests/actions/test_arrange_pipeline.py` | 4 | done |
| `tests/Core/Actions/BanIpTest.php` | `tests/actions/test_ban_ip.py` | 4 | done |
| `tests/Core/Actions/KeepOffEdgeTest.php` | `tests/actions/test_keep_off_edge.py` | 7 | done |
| `tests/Core/Actions/PruneExpiredTest.php` | `tests/actions/test_prune_expired.py` | 4 | done |
| `tests/Core/Actions/ResetCountersTest.php` | `tests/actions/test_reset_counters.py` | 4 | done |
| `tests/Core/Actions/ResolveChallengeTest.php` | `tests/actions/test_resolve_challenge.py` | 5 | done |
| `tests/Core/Actions/SyncEdgeTest.php` | `tests/actions/test_sync_edge.py` | 7 | done |
| `tests/Core/Actions/UpdateSettingsTest.php` | `tests/actions/test_update_settings.py` | 4 | done |
| `tests/Core/Alerts/AlertComposerTest.php` | `tests/alerts/test_alert_composer.py` | 6 | done |
| `tests/Core/Alerts/AlertTest.php` | `tests/alerts/test_alert.py` | 6 | done |
| `tests/Core/Alerts/AlertThrottleTest.php` | `tests/alerts/test_alert_throttle.py` | 4 | done |
| `tests/Core/Alerts/DeferredAlertsTest.php` | `tests/alerts/test_deferred_alerts.py` | 6 | done |
| `tests/Core/Alerts/SendBanAlertsTest.php` | `tests/alerts/test_send_ban_alerts.py` | 6 | done |
| `tests/Core/Alerts/SendersTest.php` | `tests/alerts/test_senders.py` | 6 | done |
| `tests/Core/Alerts/TruncateTest.php` | `tests/alerts/test_truncate.py` | 4 | done |
| `tests/Core/Auth/TotpTest.php` | `tests/auth/test_totp.py` | 1 | done |
| `tests/Core/Branding/LogoTest.php` | `tests/branding/test_logo.py` | 1 | done |
| `tests/Core/Captcha/HtmlTest.php` | `tests/captcha/test_html.py` | 5 | done |
| `tests/Core/Captcha/ImageCaptchaTest.php` | `tests/captcha/test_image_captcha.py` | 5 | done |
| `tests/Core/Captcha/ProofOfWorkCaptchaTest.php` | `tests/captcha/test_proof_of_work_captcha.py` | 5 | done |
| `tests/Core/Captcha/Psr18FormPosterTest.php` | `tests/captcha/test_urllib_form_poster.py` | 5 | done |
| `tests/Core/Captcha/ReCaptchaTest.php` | `tests/captcha/test_re_captcha.py` | 5 | done |
| `tests/Core/Captcha/SliderCaptchaTest.php` | `tests/captcha/test_slider_captcha.py` | 5 | done |
| `tests/Core/Clock/FrozenClockTest.php` | `tests/clock/test_frozen_clock.py` | 1 | done |
| `tests/Core/Components/ComponentTest.php` | `tests/components/test_component.py` | 3 | done |
| `tests/Core/CoverageEdgesTest.php` | `tests/test_coverage_edges.py` | 8 | done |
| `tests/Core/Dispatch/EventDispatcherTest.php` | `tests/dispatch/test_event_dispatcher.py` | 1 | done |
| `tests/Core/Dns/CachedResolverTest.php` | `tests/dns/test_cached_resolver.py` | 1 | done |
| `tests/Core/Dns/SystemResolverTest.php` | `tests/dns/test_system_resolver.py` | 1 | done |
| `tests/Core/Edge/AwsSigV4Test.php` | `tests/edge/test_aws_sig_v4.py` | 7 | done |
| `tests/Core/Edge/AwsWafIpSetsTest.php` | `tests/edge/test_aws_waf_ip_sets.py` | 7 | done |
| `tests/Core/Edge/AzureWafPolicyTest.php` | `tests/edge/test_azure_waf_policy.py` | 7 | done |
| `tests/Core/Edge/CloudflareIpListTest.php` | `tests/edge/test_cloudflare_ip_list.py` | 7 | done |
| `tests/Core/Edge/DesiredBlocklistTest.php` | `tests/edge/test_desired_blocklist.py` | 7 | done |
| `tests/Core/Edge/EdgeProvidersTest.php` | `tests/edge/test_edge_providers.py` | 7 | done |
| `tests/Core/Edge/EdgeSyncTest.php` | `tests/edge/test_edge_sync.py` | 7 | done |
| `tests/Core/Edge/EdgeValuesTest.php` | `tests/edge/test_edge_values.py` | 7 | done |
| `tests/Core/Edge/GoogleAddressGroupsTest.php` | `tests/edge/test_google_address_groups.py` | 7 | done |
| `tests/Core/Edge/Psr18EdgeHttpTest.php` | `tests/edge/test_urllib_edge_http.py` | 7 | done |
| `tests/Core/Fakes/ArrayCache.php` | `tests/fakes/array_cache.py` | 1 | done |
| `tests/Core/Fakes/FakeAwsWaf.php` | `tests/fakes/fake_aws_waf.py` | 7 | done |
| `tests/Core/Fakes/FakeAzure.php` | `tests/fakes/fake_azure.py` | 7 | done |
| `tests/Core/Fakes/FakeCaptcha.php` | `tests/fakes/fake_captcha.py` | 5 | done |
| `tests/Core/Fakes/FakeCloudflare.php` | `tests/fakes/fake_cloudflare.py` | 7 | done |
| `tests/Core/Fakes/FakeEdge.php` | `tests/fakes/fake_edge.py` | 7 | done |
| `tests/Core/Fakes/FakeFormPoster.php` | `tests/fakes/fake_form_poster.py` | 5 | done |
| `tests/Core/Fakes/FakeGoogleCloud.php` | `tests/fakes/fake_google_cloud.py` | 7 | done |
| `tests/Core/Fakes/FakeHttpClient.php` | `tests/fakes/fake_http_client.py` | 5 | done |
| `tests/Core/Fakes/FakeResolver.php` | `tests/fakes/fake_resolver.py` | 1 | done |
| `tests/Core/Fakes/LogoFiles.php` | `tests/fakes/logo_files.py` | 1 | done |
| `tests/Core/Fakes/Pipelines.php` | `tests/fakes/pipelines.py` | 3 | done |
| `tests/Core/Fakes/ReadCountingRules.php` | `tests/fakes/read_counting_rules.py` | 4 | done |
| `tests/Core/Fakes/RecordingDispatcher.php` | `tests/fakes/recording_dispatcher.py` | 1 | done |
| `tests/Core/Fakes/RecordingSender.php` | `tests/fakes/recording_sender.py` | 6 | done |
| `tests/Core/Fakes/ReversingSecretBox.php` | `tests/fakes/reversing_secret_box.py` | 4 | done |
| `tests/Core/Fakes/ScriptedEdgeHttp.php` | `tests/fakes/scripted_edge_http.py` | 7 | done |
| `tests/Core/Fakes/TestDatabases.php` | `tests/fakes/databases.py` | 4 | done |
| `tests/Core/Filters/CookieFilterTest.php` | `tests/filters/test_cookie_filter.py` | 2 | done |
| `tests/Core/Filters/FrequencyFilterTest.php` | `tests/filters/test_frequency_filter.py` | 2 | done |
| `tests/Core/Filters/MultiSessionFilterTest.php` | `tests/filters/test_multi_session_filter.py` | 2 | done |
| `tests/Core/Filters/RefererFilterTest.php` | `tests/filters/test_referer_filter.py` | 2 | done |
| `tests/Core/Filters/SessionLimitFilterTest.php` | `tests/filters/test_session_limit_filter.py` | 2 | done |
| `tests/Core/FirewallTest.php` | `tests/test_firewall.py` | 3 | done |
| `tests/Core/Honeypot/TrapFileTest.php` | `tests/honeypot/test_trap_file.py` | 2 | done |
| `tests/Core/Honeypot/TrapGeneratorTest.php` | `tests/honeypot/test_trap_generator.py` | 2 | done |
| `tests/Core/Honeypot/TrapSetTest.php` | `tests/honeypot/test_trap_set.py` | 2 | done |
| `tests/Core/Http/EdgeRangesTest.php` | `tests/http/test_edge_ranges.py` | 1 | done |
| `tests/Core/Http/RequestPathTest.php` | `tests/http/test_request_path.py` | 1 | done |
| `tests/Core/Http/VisitorFactoryTest.php` | `tests/http/test_visitor_factory.py` | 1 | done |
| `tests/Core/Logs/LogEntryTest.php` | `tests/logs/test_log_entry.py` | 4 | done |
| `tests/Core/Net/HostnameTest.php` | `tests/net/test_hostname.py` | 1 | done |
| `tests/Core/Net/IpAddressTest.php` | `tests/net/test_ip_address.py` | 1 | done |
| `tests/Core/Net/IpRangeTest.php` | `tests/net/test_ip_range.py` | 1 | done |
| `tests/Core/Net/IpSetTest.php` | `tests/net/test_ip_set.py` | 1 | done |
| `tests/Core/Pipeline/OrderJudgeTest.php` | `tests/pipeline/test_order_judge.py` | 3 | done |
| `tests/Core/Pipeline/PipelineLayoutTest.php` | `tests/pipeline/test_pipeline_layout.py` | 3 | done |
| `tests/Core/Pipeline/PipelineTrialTest.php` | `tests/pipeline/test_pipeline_trial.py` | 3 | done |
| `tests/Core/Pipeline/StageDescriptionTest.php` | `tests/pipeline/test_stage_description.py` | 4 | done |
| `tests/Core/PlainPhpAlertsTest.php` | `tests/test_plain_python_alerts.py` | 6 | done |
| `tests/Core/PlainPhpEdgeTest.php` | `tests/test_plain_python_edge.py` | 7 | done |
| `tests/Core/PlainPhpSetupTest.php` | `tests/test_plain_python_setup.py` | 5 | done |
| `tests/Core/Probes/ProbeCatalogueTest.php` | `tests/probes/test_probe_catalogue.py` | 2 | done |
| `tests/Core/Probes/ProbePatternTest.php` | `tests/probes/test_probe_pattern.py` | 2 | done |
| `tests/Core/Probes/StaticAppRoutesTest.php` | `tests/probes/test_static_app_routes.py` | 2 | done |
| `tests/Core/Queries/DashboardTest.php` | `tests/queries/test_dashboard.py` | 4 | done |
| `tests/Core/ReleaseTest.php` | `tests/test_release.py` | 8 | done |
| `tests/Core/Rules/HeaderRuleTest.php` | `tests/rules/test_header_rule.py` | 2 | done |
| `tests/Core/Rules/HoneypotRuleTest.php` | `tests/rules/test_honeypot_rule.py` | 2 | done |
| `tests/Core/Rules/IpRuleTest.php` | `tests/rules/test_ip_rule.py` | 2 | done |
| `tests/Core/Rules/ProbeRuleTest.php` | `tests/rules/test_probe_rule.py` | 2 | done |
| `tests/Core/Rules/RdnsRuleTest.php` | `tests/rules/test_rdns_rule.py` | 2 | done |
| `tests/Core/Rules/RequestedBansTest.php` | `tests/rules/test_requested_bans.py` | 3 | done |
| `tests/Core/Rules/RuleListRuleTest.php` | `tests/rules/test_rule_list_rule.py` | 2 | done |
| `tests/Core/Rules/RuleTest.php` | `tests/rules/test_rule.py` | 2 | done |
| `tests/Core/Rules/TemporaryBansTest.php` | `tests/rules/test_temporary_bans.py` | 3 | done |
| `tests/Core/Rules/TripwireTest.php` | `tests/rules/test_tripwire.py` | 2 | done |
| `tests/Core/Rules/TrustedBotRuleTest.php` | `tests/rules/test_trusted_bot_rule.py` | 2 | done |
| `tests/Core/Rules/UserAgentRuleTest.php` | `tests/rules/test_user_agent_rule.py` | 2 | done |
| `tests/Core/Settings/SettingsTest.php` | `tests/settings/test_settings.py` | 4 | done |
| `tests/Core/Storage/DatabaseTest.php` | `tests/storage/test_database.py` | 4 | done |
| `tests/Core/Storage/EdgeStateValuesTest.php` | `tests/storage/test_edge_state_values.py` | 4 | done |
| `tests/Core/Storage/InMemoryCounterStoreTest.php` | `tests/storage/test_in_memory_counter_store.py` | 4 | done |
| `tests/Core/Storage/InMemoryStoresTest.php` | `tests/storage/test_in_memory_stores.py` | 4 | done |
| `tests/Core/Storage/PdoStoresTest.php` | `tests/storage/test_sql_stores.py` | 4 | done |
| `tests/Core/Storage/SimpleCacheCounterStoreTest.php` | `tests/storage/test_cache_counter_store.py` | 4 | done |
| `tests/Core/VisitorTest.php` | `tests/test_visitor.py` | 1 | done |
