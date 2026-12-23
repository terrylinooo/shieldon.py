# Changelog

All notable changes to this package are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the package
uses [Semantic Versioning](https://semver.org/). The version is this
package's own and does not follow the PHP Shieldon release; 1.0.0 matches
the behaviour of Shieldon 3.x Core.

## [Unreleased]

### Added

- The admin panel, a preview (`shieldon.panel`): the PHP package's React
  frontend copied into `resources/panel` (with the panel contract in
  `contracts/panel` and the screenshot harness), built and bundled in the
  wheel; `AsgiPanel` and `WsgiPanel` serving the login page, the pages of
  the panel (the HTML shell and its bootstrap), the built files under
  `/static/` and the logo, under `/shieldon` by default (`PanelOptions`).
  Accounts (`InMemoryAccountStore`, `SqlAccountStore`), passwords hashed
  with PBKDF2-HMAC-SHA256 in a PHC string the three ports share
  (`PasswordHasher`), server-side sessions behind an opaque cookie
  (`InMemorySessionStore`, `SqlSessionStore`, `PanelSchema`, whose
  `shieldon_panel_users` table is apart from the PHP package's
  `shieldon_users`), a route table held to the contract's operations
  (`shieldon.panel.routes`), and the
  `shieldon admin` command (`python -m shieldon admin`): create an account,
  the first Owner included, set a password, list the accounts. The
  panel's API comes in the next stages. `scripts/panel-check.sh` runs the
  frontend's gates and checks the bundled build; `scripts/check_dist.py`
  checks that the wheel and the sdist ship it; `scripts/panel-diff.sh`
  shows what changed upstream. See `PANEL.md`.
- The admin panel's sign-in and Account page (stage P1b): `GET
  /api/auth/session`, `POST /api/auth/login`, `/two-factor`, `/logout`
  and `/confirm` (sudo mode, 15 minutes), `GET /api/account`, `PUT
  /api/account/password` and the two-factor setup, recovery codes and
  turning it off, answered as the contract says (statuses, `reason`s, the
  CSRF check's 419, the sign-in throttle and the routes' rate limits with
  their headers). TOTP secrets are sealed with the panel's secret key
  (`PanelSecretBox`, encrypt-then-MAC on HMAC-SHA256), recovery codes kept
  as hashes; session ids are renewed on signing in, out and confirming.
  New stores: `InMemoryLimitStore` and `SqlLimitStore` (the counters),
  `InMemoryTwoFactorPolicyStore` and `SqlTwoFactorPolicyStore` (the roles
  that must use two-factor authentication), in the `panel_limits` and
  `panel_files` tables; `PanelOptions.audit` takes the audit events
  (`PanelAudit`) until the audit log arrives; every store, by one path, in
  `shieldon.panel.stores`. The API's answers are `Cache-Control:
  no-store, private`, and a JSON body PHP's `json_decode()` refuses (a
  lone surrogate, nested deeper than 512) is empty input. The contract's 76 cases of
  these operations are replayed and checked against `openapi.json`, and
  the Login and Account screenshots match the baselines
  (`scripts/panel-screenshots.sh`).
- The admin panel's read-only pages (stage P2a): `GET /api/dashboard`,
  `/api/edge`, `/api/rules` and `/api/rules/{ip}`, `/api/logs`,
  `/api/audit`, `/api/users`, `/api/settings`, `/api/system` and `POST
  /api/system/network-checks`, with the contract's permissions, paging,
  filters, 422 messages and order. The audit log is kept and read back
  (`AuditLog`, `InMemoryAuditLog`, `SqlAuditLog` in the `panel_audit`
  table, made by `migrate`, with the columns of the Go and TypeScript
  ports' table; `PanelOptions.audit` defaults to the in-memory one, which
  keeps the last 10,000 entries): signing in and the account's changes
  are recorded and the Audit page lists them. A failure to write an audit
  record is logged (`shieldon.panel`) and never fails the request, so a
  site that has not run `shieldon migrate` yet still signs in. `PanelOptions` takes the firewall's stores
  (`rules`, `logs`, `settings`, `edge_state`), its configuration
  (`static_settings`, `schema`, `stages`), `edge_http`, `secret_box` and
  `system`, and `build()` fills them from the configuration. The System
  page reports this port's runtime, storage and `SHIELDON_*` variables,
  with health checks (each store, the settings, the pipeline, the sign-in,
  each edge firewall, asked for its list by the network checks). The
  frontend says `shieldon migrate`, `ShieldonConfig` and Python where the
  PHP package names `php artisan`, `.env` and Laravel, in all 15
  languages. 134 of the contract's cases are replayed, and the Dashboard,
  Rules, Logs, Audit, Users, Settings and System screenshots match the
  baselines outside the allow-list.
- The admin panel's Edge firewalls and Rule components pages, read only
  (stage P2b): `POST /api/edge/test/{provider}` (the provider built from
  the settings in force reads its list; a failure says why without a
  credential), `GET /api/edge/blocklist/{provider}` (held, waiting and
  kept-off entries, as the next sync would push them), `GET
  /api/edge/ranges`, `/api/edge/ranges/{edge}` and its `check`, `GET
  /api/components`, `POST /api/components/pipeline/check` and
  `/api/components/trial` (a sample request run through the stages
  checked in memory; nothing counted or stored), `GET
  /api/components/probes` and `POST /api/components/probes/test`. The
  components built in the panel are kept in Core
  (`ComponentRepository`: `InMemoryComponentRepository`,
  `SqlComponentRepository` in the new `components` table, made by
  `migrate`; `Setup.components`), and the dashboard, the System page and
  the Rule components page show them in the pipeline. `PanelOptions`
  takes `components`, `edge_ranges` (`ShippedEdgeRanges`) and `routes`;
  `build()` takes `routes`. 193 of
  the contract's cases were replayed then, and the Edge, EdgeBlocklist,
  EdgeRanges and Components screenshots match the baselines.
- The panel follows the contract at 1.3.0 (PHP commit `f5b4092`): every
  word of the frontend's about the PHP package that the contract lists
  (its commands, `config/shieldon.php`, `.env`, Laravel, its
  TrustProxies, cached routes and session middleware, `laravel/mcp`, a
  Blade component) is this port's, in all 15 languages: `static_settings`,
  the stages given to `build(stages=...)` (the Rule components page's
  default order), `ShieldonConfig` and its `SHIELDON_*` variables,
  `VisitorFactory`, `EdgeRanges.write()`, `SyncEdge`, `BanIp`, `TrapGenerator`,
  `CookieFilter.script()`; the REST API and the MCP server are "not
  available in this port yet". `getPipeline`'s built-in stage
  descriptions are this port's own (`PipelineStage.description` is
  `x-shieldon-ecosystem`), and the case replay compares them as such.
- The pipeline the panel stores is the one the firewall runs, as in the
  PHP package. `Setup.firewall()` (with no pipeline) runs
  `Setup.pipeline`, a `RunningPipeline`: the stages given to
  `build(stages=...)` in their default order (Shieldon's own by id, such
  as `"frequency"`, built from the settings in force; an app's stage
  class or a stage built already; the PHP package's list by default),
  Shieldon's own stages left out offered switched off, and the components
  built in the panel, arranged by `pipeline.order`, `pipeline.enabled` and
  `pipeline.disabled` (`PipelineLayout`'s rules). `build(factories=...)`
  builds a stage by its id from a `StageContext` (the settings in force,
  the layout, the stores) only when it is switched on, and may replace how
  one of Shieldon's own is built; `build(resolver=...)` gives the DNS
  lookups (`SystemResolver()`). The stored settings are read on every
  request, with no cache, and the stages rebuilt only when they or the
  components switched on change, so a change is in force on the next
  request in every process sharing the store, without a restart; thread
  safe, and a stage switched off is never built. One catalogue
  (`shieldon.pipeline.pipeline_catalog.PipelineCatalog`, with
  `running()` as PHP's) and one builder (`shieldon.pipeline.stage_factory.StageFactory`,
  now for every built-in stage) serve the firewall, the dashboard, the
  System page, `getPipeline`, `checkPipeline`, `trialPipeline` and the
  probe pages, so the tester runs the stages as the firewall builds them
  (an app's stage by its factory, no more a bare 500). `PanelOptions.pipeline`
  (set by `build()`) gives the panel the firewall's pipeline;
  `PanelOptions.factories` replaces `build_app_stage`. The settings'
  loader (`shieldon.settings.settings_loader.SettingsLoader`, PHP's
  `SettingsLoader`, with `DEFAULT_SETTINGS`) moved into the core.
  `Firewall`, `ResolveChallenge` and `ResetCounters` take any `Pipeline`
  (`shieldon.contracts.pipeline`). An `InspectionPipeline` built by hand
  still runs (`Setup.firewall(pipeline)`, or `Firewall(...)`), and the
  panel's order and switches do not apply to it. The System page warns
  only when the last `Setup.firewall(pipeline)` call was made in the
  process that serves it (a later `Setup.firewall()` clears it); a
  `Firewall(...)` built by hand, or a call made in another process,
  cannot be seen, and the page's OK row says only that the stored stages
  build and that `Setup.firewall()` runs them. It also says whether the
  stages in force can be built. `Setup.resolve_challenge()` resets the
  counts of the pipeline the last `Setup.firewall()` call runs.
  `SqlComponentRepository.only()` reads the rows asked for alone.
- The admin panel's changes (stage P3): every control the pages show now
  changes the firewall. `POST /api/rules`, `PUT` and `DELETE
  /api/rules/{ip}` (`BanIp`, `AllowIp`, `UnbanIp`, `RevokeAllow`,
  `ResetCounters`); `PUT /api/settings` (`UpdateSettings`, with "Use
  config value" as `forget`, each value checked by the schema and the
  edge and probe settings by building them; the edge credentials only
  with `edge_credentials:update` and sudo mode); `POST` and `DELETE
  /api/logo` (a `multipart/form-data` upload checked by `Logo`; new
  `InMemoryLogoStore`, the default, and `SqlLogoStore` in `panel_files`,
  which `build()` gives on a SQL database; `NoLogoStore` is gone); `POST
  /api/users`, `PUT` and `DELETE /api/users/{id}`, its `password` and
  `two-factor`, `PUT /api/users/two-factor-policy` (Owners only, in sudo
  mode, never the last Owner; `Accounts.update()` and `delete()`,
  `AccountStore.delete()`); `POST /api/edge/sync`, the edge blocklist's
  `POST` and `remove`, the edge ranges' `POST`, `DELETE`, `reset` and
  `refresh` (written by `ShippedEdgeRanges(directory)`, which
  `build(edge_ranges=...)` takes; `EdgeRanges.write()` and `export()`
  take the day of an edit; new `InMemoryEdgeRanges`); `PUT` and `DELETE
  /api/components/pipeline` (`ArrangePipeline`, with PHP's version check,
  its sudo mode for a change that opens the firewall up, and its refused
  orders) and `POST`, `PUT`, `DELETE /api/components{/id}`. Each has the
  contract's permission, sudo mode, CSRF check, rate limit and audit
  record, and a change the edge should see runs a sync in the request
  when `edge.sync_on_change` is on. 350 of the contract's cases are
  replayed, and real requests through the WSGI and ASGI middleware show
  each change in force on the next request
  (`tests/middleware/test_panel_writes_in_force.py`).
- Choosing the storage by configuration (`shieldon.config`), as the PHP
  package's `config/shieldon.php` does: `ShieldonConfig` (from a mapping,
  JSON, a file or the environment: `SHIELDON_DB_DRIVER`, `SHIELDON_DB_PATH`,
  `SHIELDON_DB_PREFIX`, `SHIELDON_COUNTERS_DRIVER`,
  `SHIELDON_PANEL_SESSIONS_DRIVER`, `SHIELDON_PANEL_PATH`,
  `SHIELDON_PANEL_SECRET_KEY`, `SHIELDON_PANEL_SESSION_MINUTES`; the
  configuration wins over the environment) picks the database (`memory`,
  `sqlite` from a path, `mysql` or `pgsql` on the app's DB-API connection
  or a function opening one, the table prefix), the counters (`database`,
  `cache`, `memory`) and the panel's sessions and options; `build()` makes
  every store, the firewall's pieces (`firewall()`, `rule_list_rule()`,
  `temporary_bans()`, `requested_bans()`, `resolve_challenge()`,
  `prune_expired()`) and the panel's options and apps, in a `Setup` with
  `migrate()` for every table. A wrong key is a `ConfigError` naming it,
  and the variable a value (or the driver an error is about) came from;
  a connection string given as a driver is never echoed. Every
  section's resolved driver reads as `kind` (`database.kind`,
  `counters.kind`, `panel.sessions.kind`). The environment never gives
  half of another database: a configured `database.path` drops
  `SHIELDON_DB_DRIVER`, a configured connection or non-SQLite driver drops
  `SHIELDON_DB_PATH`. A `database.connection` function is called once
  and what it returns is checked at `build()`. `CacheSessionStore` keeps the panel's sessions in any `Cache`. The
  `shieldon` command reads the same configuration (`--config FILE`, the
  environment variables, `--database PATH`), gains `shieldon migrate`, and
  runs from an app's own script on its connection
  (`shieldon.cli.main.run(argv, config)`, which refuses `admin` on the
  `memory` driver); its `--database` and `--prefix` are laid over the
  file and the environment before anything is checked, and it ignores the
  counters and sessions drivers it never uses. `SHIELDON_DB_PATH`
  replaces `SHIELDON_DATABASE`, which the command names when it is still
  set. Only `shieldon.cli` may import `shieldon.config` (an architecture
  rule), so the core never pulls in the panel through it. Constructing each store stays the other way.
  `Database.check_prefix()` checks a table prefix.
- `Database.table()` and `Database.name()` take the set of tables to
  name (`among`, `Database.TABLES` by default), so a caller with tables
  of its own (the panel) names them without Core listing them.

- Every setting the panel's Settings page stores is in force on the next
  request or run: `Setup.firewall()` reads `bans.temporary_seconds`
  (None: no temporary ban) and `ipv6_prefix` on each blocked request
  (`Firewall` takes a function for its bans); `Setup.guard()` builds the
  middleware's `Guard` with the CAPTCHA `captcha.driver` names among
  `build(captchas=...)` (`Guard(captcha=...)` takes a function) and
  `DefaultPages` reading `pages.show_reason` and `pages.contact_url`
  (`PageOptions`; the contact link is new); `Setup.prune()` and the
  `shieldon prune` command keep `logs.retention_days`;
  `Setup.ban_alerts()` alerts for the events `notifications.events`
  names (`SendBanAlerts` takes a function for its kinds);
  `Setup.sync_edge()` and the `shieldon edge-sync` command push the bans
  with the edge settings and credentials the panel stored. A permanent
  ban or escalation the firewall makes starts an edge sync in the
  background when `edge.sync_on_change` is on. `build(events=...)` is
  told of the firewall's and the panel's events.
- `build(trusted_edge=..., edge_proxies=..., trust_unix_socket=...)` and
  `Setup.visitors()`: the client's address read behind an edge network,
  from its ranges as the panel's Edge firewalls page keeps them, in force
  on the next request (`EdgeVisitors`; the middleware and the panel take
  a `VisitorFactory` or a function returning one). The ranges are kept
  in the database (`SqlEdgeRanges`, in `panel_files`), which every server
  reads within a minute; `getEdge`'s `trusted_proxy`, `listEdgeRanges`'
  `preset` and `active` name that edge.

### Changed

- `Setup.firewall()` no longer takes `ban_seconds`, and
  `Setup.temporary_bans()` returns None when `bans.temporary_seconds` is
  None: the length comes from the settings in force.
- The Settings page offers and accepts only the CAPTCHA drivers given to
  `build(captchas=...)`.
- The descriptions of the stored rules, honeypot, JavaScript cookie and
  sessions-per-client stages name this port's own API (`BanIp`,
  `AllowIp`, `TrapGenerator`, `TrapFile`, `CookieFilter.script()`, the
  middleware's `session_id` reader) where they named a ban command, the
  trap file's maker, "the cookie script" and a session middleware.

## [1.0.0] - Unreleased

The first release: Shieldon 3.x Core in Python, with ASGI and WSGI
middleware.

### Added

- Quality gates before any feature code: `scripts/check.sh` (ruff format,
  ruff lint, mypy --strict, an architecture test that allows only standard
  library imports, and pytest with a 100% line coverage gate), and a CI
  workflow running it on Python 3.12, 3.13 and 3.14.
- `PORTING.md`: conventions, the stage plan computed from the PHP dependency
  graph, the architecture rules to port, and a checklist of every PHP Core
  file. `tests/test_porting.py` checks the checklist against a snapshot of
  the PHP dependency graph (`scripts/php_deps.py`).
- Architecture rules beyond the PHP ones: every package has an
  `__init__.py`, no `random`, no dynamic imports, only the middleware
  imports the middleware, and `# pragma: no cover` only with a platform
  justification.
- Stage 1, foundations: every enum (`shieldon.enums`, PHP values kept); IP
  addresses, ranges, sets and hostnames (`shieldon.net`); clocks and
  whole-second UTC times (`shieldon.clock`); the event dispatcher
  (`shieldon.dispatch`); permissions and roles (`shieldon.access`); TOTP and
  recovery codes (`shieldon.auth`); custom logos (`shieldon.branding`);
  system and cached DNS resolvers with forward confirmation
  (`shieldon.dns`); request paths, trusted proxies, the shipped edge ranges
  (as JSON) and `VisitorFactory` for WSGI environs, ASGI scopes and server
  params (`shieldon.http`); `Visitor`, `Rule`, `EdgeEntry`, `EdgeSafety`;
  the contracts and events whose dependencies are in this stage.
- Architecture rules: contracts are Protocols, events are `@final` frozen
  dataclasses, alert, dispatch and edge classes are `@final` and import no
  network module.
- Stages 2 to 5: detection (inspection, rules, probes, honeypot), the
  components, the inspection pipeline and `Firewall`, storage, logs and
  panel queries, and the CAPTCHA drivers with the block page.
- Stage 6, alerts (`shieldon.alerts`): `Alert`, `AlertComposer` (English
  messages, your own messages or a callable for translations, plural
  forms, a time zone that defaults to UTC without a time zone database),
  `AlertChannels`, `AlertThrottle`, `SendBanAlerts` (throttled and
  unthrottled), `DeferredAlerts`, the Slack, Discord and Telegram senders,
  `UrllibWebhookPoster` on any `HttpClient` (`UrllibClient` reading at most
  256 KiB by default), `AlertFailed` errors that never quote a webhook URL
  or token, and the `AlertSender`, `AlertWriter` and `WebhookPoster`
  contracts.
- Stage 7, edge firewalls (`shieldon.edge`): `EdgeSync` reconciling the
  site's permanent bans with Cloudflare Lists (`CloudflareIpList`), AWS WAF
  IP sets (`AwsWafIpSets`, with its own SigV4 signer `AwsSigV4`), Google
  Cloud Armor address groups (`GoogleAddressGroups`, `GoogleServiceAccount`
  signing its JWT with a pure-Python RS256 signer, or a `signer` you give
  it) and Azure WAF custom rules (`AzureWafPolicy`,
  `AzureClientCredentials`); `EdgeProviders` building them from settings,
  the `SyncEdge` action and `EdgeSynced` event, `UrllibEdgeHttp` on any
  `HttpClient` (`UrllibClient` reading at most 16 MiB by default, a longer
  answer raising the new `ResponseTooLarge`), `EdgeSyncFailed` and
  `InvalidEdgeSetting` errors that never quote a key or token, and the
  `EdgeHttp` contract.
- Stage 8, settings, actions and middleware: run-time settings
  (`shieldon.settings`: `Setting`, `SettingsSchema`, `Settings`,
  `InvalidSetting`, `UnreadableSecret`, and the `SecretBox` contract that
  seals stored credentials); the remaining actions (`AllowIp`,
  `RevokeAllow`, `UnbanIp`, `ResetCounters`, `PruneExpired`,
  `UpdateSettings`, `ArrangePipeline`, `KeepOffEdge`); the framework
  integration (`shieldon.middleware`): `Guard`, which answers a blocked
  visitor with a block page (403 or 503, `Retry-After`) and a challenged
  one with the CAPTCHA, whose form posts to `/shieldon/challenge` and is
  answered without being inspected (422 for a wrong answer, a 303 back to
  the page once solved), `WsgiMiddleware` (PEP 3333) and `AsgiMiddleware`
  (ASGI 3, the core in a worker thread, refused WebSockets closed before
  they are accepted, the `root_path` kept), both leaving the verdict in
  `shieldon.verdict`, inspecting a request once, and taking a Guard or a
  function returning the one in force; replaceable `Pages`, and
  `DefaultPages` with the queue position and an opt-in reason;
  `VisitorFactory(trust_unix_socket=True)` for a proxy on a Unix socket.
- Documentation: the README, how it works, framework recipes (Django,
  Flask, FastAPI, Starlette, Litestar, Quart, Falcon, Pyramid, Bottle,
  Sanic, aiohttp), the setup without a framework, the CAPTCHA drivers,
  and settings and actions. `tests/test_release.py` checks the changelog
  against the version and every import and link the docs show.
