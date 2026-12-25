# The admin panel

`shieldon.panel` serves the Shieldon admin panel: the PHP package's React
frontend (unchanged but for this port's words where it names PHP), and
the server side of the panel contract
(`contracts/panel`). The panel lives in the same package as the firewall;
it shares no account, session or data with a PHP install.

This is a preview, built in stages:

| Stage | What it serves | Status |
| --- | --- | --- |
| P1a | The frontend copied, built and bundled; the HTML shell of every page (`getLoginPage`, `getShellHome`, `getShellPage`), the built files, the logo (`getLogo`); accounts, passwords, sessions; the `shieldon admin` command | done |
| P1b | Signing in and out (`getSession`, `login`, `verifyTwoFactor`, `logout`), sudo mode (`confirmPassword`), the account (`getAccount`, `changePassword`, `beginTwoFactor`, `confirmTwoFactor`, `regenerateRecoveryCodes`, `disableTwoFactor`); the CSRF check, the sign-in throttle, the routes' rate limits; the Login and Account screenshots | done |
| P2a | The read-only pages: the dashboard (`getDashboard`, with `getEdge`), the rules (`listRules`, `getRule`), the firewall log (`listLogs`), the audit log (`listAudit`, kept in `panel_audit`), the users (`listUsers`), the settings (`getSettings`), the system page (`getSystem`, `runNetworkChecks`); the frontend's words about PHP on these pages; the Dashboard, Rules, Logs, Audit, Users, Settings and System screenshots | done |
| P2b | The Edge firewalls and Rule components pages, read only: an edge provider's test (`testEdgeProvider`), its blocklist (`getEdgeBlocklist`), the edge networks' ranges (`listEdgeRanges`, `getEdgeRanges`, `checkEdgeRange`), the pipeline (`getPipeline`, `checkPipeline`, `trialPipeline`), the probes (`getProbes`, `testProbe`); the components built in the panel kept in Core's `components` table; the frontend's words about PHP on these pages; the Edge, EdgeBlocklist, EdgeRanges and Components screenshots | done |
| P3 | Every change the pages make: the rules (`createRule`, `updateRule`, `deleteRule`), the settings (`updateSettings`, "Use config value" included) and the logo (`uploadLogo`, `deleteLogo`), the users and the two-factor policy (`createUser`, `updateUser`, `deleteUser`, `setUserPassword`, `resetUserTwoFactor`, `updateTwoFactorPolicy`), the edge (`syncEdge`, `addToEdgeBlocklist`, `removeFromEdgeBlocklist`, `addEdgeRanges`, `removeEdgeRanges`, `resetEdgeRanges`, `refreshEdgeRanges`), the pipeline and the components (`arrangePipeline`, `resetPipeline`, `createComponent`, `updateComponent`, `deleteComponent`); each through Core's actions on the firewall's own stores, so the next request of the middleware applies it | done |
| later | The REST API and its keys and docs, the approvals, the MCP server | |

## What is where

| Path | What it is |
| --- | --- |
| `resources/panel/` | The frontend (React 19, TypeScript, Tailwind 4, Vite), copied from the PHP repository's `resources/panel` at `UPSTREAM`, with its tests, configuration and lock file. This port maintains its copy; the differences are listed below. |
| `resources/panel/UPSTREAM`, `contracts/panel/UPSTREAM` | The PHP commit both were copied from (`f5b4092`, full hash; the contract at 1.3.0), one line. |
| `contracts/panel/` | The panel contract, copied verbatim (`openapi.json`, `README.md`, `seed.json`, `cases/`, `screenshots/`...). Never edited here: a change to it is made in the PHP repository first. |
| `scripts/panel-screenshots.mjs`, `scripts/panel-screenshots.test.mjs` | The contract's screenshot harness and its tests, copied verbatim. |
| `resources/panel-fixtures/rest-openapi.json` | The PHP repository's `docs/3.x/openapi.json` at `UPSTREAM`, which one frontend test reads (see below). |
| `src/shieldon/panel/static/` | The build (`npm run build`), committed and shipped in the wheel and the sdist: nobody installing the package needs Node. |
| `src/shieldon/panel/` | The server: `Panel`, `AsgiPanel`, `WsgiPanel`, `PanelOptions`, the routes, the accounts, sessions, sign-in (`auth/`), rate limits (`limits/`), the audit hook (`audit/`), the audit log (`audit/`), the firewall's stores and setup as the pages read them (`firewall/`), the System page and its health checks (`system/`), the API's handlers (`api/`) and the logo. |
| `scripts/panel_dev_server.py`, `scripts/panel-screenshots.sh` | Development only: the panel on the contract's seed, and the harness run against it (see "Screenshots"). |
| `src/shieldon/cli/` | The `shieldon` command, its `admin` and `migrate` tasks, and `run(argv, config)`. |
| `src/shieldon/config/` | The configuration (`ShieldonConfig`, `build()`, `Setup`) that makes the panel's stores and options with the firewall's. |

## Building and the gates

Node 22 is a development tool only (`resources/panel/package.json` asks for
20.19 or later):

```bash
scripts/panel-check.sh
```

runs what the PHP repository's CI runs for the panel (`npm ci`, `npm run
lint`, `npm run typecheck`, `npm run coverage` at 100% statements,
branches, functions and lines), the screenshot harness's tests (`node
--test scripts/`), then `npm run build` and fails when the fresh build
differs from the committed `src/shieldon/panel/static`. The CI's `panel`
job runs it; the Python gate stays `scripts/check.sh`. After changing
anything in `resources/panel`, run it and commit the build.

The build is reproducible: at `UPSTREAM` it is byte for byte the PHP
repository's `public/` (the same manifest and hashed names).

The server reads the build as PHP's `PanelAssets` does: the entry script
and stylesheets are Vite's `manifest.json` entry for `src/main.tsx`, the
favicons sit beside it. Files under `assets/` carry their content's hash
and are served with `Cache-Control: public, max-age=31536000, immutable`;
the favicons with `public, max-age=86400`; every file with
`X-Content-Type-Options: nosniff`. Only the files found in the build are
served, by their exact names; `manifest.json` is not.

## What differs from PHP

The frontend is the PHP repository's, byte for byte, but for these, each
needed because the PHP repository holds files this one does not, or names
PHP, Laravel and their commands where this port has its own:

- `resources/panel/vite.config.ts`:
  - `build.outDir` is `../../src/shieldon/panel/static` (PHP:
    `../../public`), where the package ships it;
  - `test.coverage.include` is `src/**` alone: PHP also covers its CAPTCHA
    scripts (`src/Core/Captcha/scripts`) and the honeypot's Vite plugin
    (`resources/vite`) there;
  - a Vite plugin (`portFixtures`) points `test/apidocs.test.tsx`, as
    Vitest loads it, from `../../docs/3.x/openapi.json` (the PHP REST
    API's document, outside the frontend) to
    `../panel-fixtures/rest-openapi.json`, the same file; it fails the run
    if the test stops reading that path, so an upstream change is not
    missed. The test file itself is unchanged.
- Not copied: `test/challenge-form.test.ts`, `test/proof-of-work.test.ts`,
  `test/slider.test.ts`, `test/honeypot-plugin.test.ts` and
  `test/fixtures/`. They test the PHP package's own files (its CAPTCHA
  scripts, reading `ProofOfWorkCaptcha.php` and `SliderCaptcha.php` for
  their constants, and its honeypot Vite plugin), not the panel. The
  CAPTCHA scripts this port ships (`src/shieldon/captcha/scripts`) are
  byte for byte the PHP ones.
- This port's words over the copied dictionaries:
  `resources/panel/src/i18n/port/<locale>.ts` (one module per locale, all
  15) holds every key the contract README's "The frontend's own words"
  lists (contract 1.3.0), reworded for this port; `src/i18n/index.tsx`
  merges each over its locale (`{ ...en, ...enPort }`), so every other
  message stays upstream's and the copied locale files are unedited (the
  contract allows editing their values in place; a module per locale
  keeps `panel-diff.sh` readable). The words used: `shieldon migrate`;
  the settings given in code, `static_settings`, for
  `config/shieldon.php` and `.env` (an edge credential, the settings'
  static layer, the scanner probes, `rules.header.deny`); on the Rule
  components page, the stages given to `build(stages=...)` for
  `config/shieldon.php`'s default order and switches (as the System
  page's "Rule components on" row says; `pipeline.order` is read from the
  store only, while `pipeline.enabled` and `pipeline.disabled` may also
  come from `static_settings`), and "Back to the configuration" returns
  to that order; `panel.logo_url`; `ShieldonConfig`, its
  `SHIELDON_*` variables and `database.driver` / `counters.driver`; the
  Python runtime and the server interface (ASGI, WSGI) for PHP and
  Laravel; `build(trusted_edge=...)` and the `Setup.visitors()` the
  middleware is given for Laravel's TrustProxies and the trusted-proxy
  preset; downloading Azure's weekly list and adding its ranges on the
  page for `php artisan shieldon:edge-ranges azure --file`; the
  scheduled `shieldon edge-sync` for `shieldon:edge-sync`; `BanIp` and `AllowIp`,
  `TrapGenerator` and `TrapFile`, `CookieFilter.script()` and the
  middleware's `session_id` reader for `shieldon:ban`, `shieldon:honeypot
  generate`, the Blade component and Laravel's session middleware; the
  app's own store for a class bound in Laravel's container; a restart
  for Laravel's configuration and route caches. The REST API and the MCP
  server, which this port does not serve yet, are "not available in this
  port yet" (`mcp.status.not_routed`, `mcp.disabledHint`,
  `mcp.notInstalledHint`, `mcp.notRoutedHint`, `mcp.install`,
  `system.hint.restNotRouted`, `system.state.not_routed`,
  `system.state.auth_mode.gate`, `system.row.mcp_package`,
  `apiDocs.status.not_routed`, `apiDocs.disabledHint`,
  `apiDocs.notRoutedHint`, `apiDocs.mcp.noSchemas`). The keys reworded:
  `edge.unreadable`, `edgePage.intro`, `edgePage.proxyNone`,
  `edgePage.proxyHint`, `blocklist.keepBanNote`,
  `ranges.manualList`, `secret.hintConfig`, `settings.intro`,
  `components.how.config`, `components.stored`, `components.fromConfig`,
  `components.resetConfirm`, `components.resetDone`, `probes.intro`,
  `stage.rule_list.description`, `stage.honeypot.description`,
  `stage.header.description`, `stage.cookie.description`,
  `stage.multi_session.description`, `logo.configured`,
  `help.edge.sync_on_change`, `help.edge.providers.google.credentials`,
  the thirteen REST API and MCP keys above, `system.intro`,
  `system.configCached`, `system.routesCached`, `system.healthIntro`,
  `system.healthNetworkIntro`, `system.envVar`, `system.storageIntro`,
  `system.storage.custom`, `system.storage.settings.what`,
  `system.storage.hint.per_request`, `system.storage.hint.undefined`,
  `system.row.php`, `system.row.laravel`,
  `apiDocs.mcp.limit.never_block`; and, outside the list,
  `system.storage.status.per_request` and `system.row.app_key`. Five keys
  of the list keep upstream's words, which name nothing this port lacks:
  `help.edge.skip_trusted_bots` (`TrustedBotRule` is this port's class
  of the same name), `ranges.intro` (the ranges are in the database every
  server reads, `SqlEdgeRanges`, as PHP's), `system.row.environment`, `system.row.config_cached`
  and `system.row.routes_cached` (plain labels of rows this port never
  sends). The Edge firewalls page's "trusted-proxy preset" words
  (`ranges.cardIntro`, `ranges.summaryIntro`, `ranges.preset`,
  `ranges.active`, `ranges.notActive`), which the contract does not list,
  stay as upstream: the edge given to `build(trusted_edge=...)` is this
  port's preset, and the page marks it in use. The tests that assert those texts say this port's
  (`test/apidocs.test.tsx`, `test/apikeys.test.tsx`,
  `test/components.test.tsx`, `test/edge.test.tsx`,
  `test/edgepage.test.tsx`, `test/logo.test.tsx`, `test/system.test.tsx`).
  `test/auth.test.tsx` waits for the page's title, which an effect sets
  after the heading is on the page.
  The three such texts the components write themselves stay as upstream
  wrote them, as the contract says: `php artisan shieldon:admin create`
  on the login page before the first Owner exists (this port's command
  is `shieldon admin create`, see below), `composer require laravel/mcp`
  under `mcp.install` (only for an MCP status this port never answers),
  and `config/shieldon.php` in `system.variablesIntro` (this port always
  answers `SystemInfo.config_file`, so the page names its own).

- Kept as upstream wrote them, though they do not hold here:
  `resources/panel/package.json`'s `description` and
  `resources/panel/README.md` say the build goes to `../../public` (the
  PHP package's); here it goes to `src/shieldon/panel/static`, as
  `vite.config.ts` says. They stay unedited so the copy keeps matching
  `UPSTREAM`.

`scripts/panel-diff.sh` lists exactly these as "differs on purpose" and
fails on any other difference. The files edited in a few lines
(`vite.config.ts`, `src/i18n/index.tsx` and the seven tests above) are
listed with the number of lines their edit changes: the script shows
their diff against `UPSTREAM` and fails when the count is another, so an
unintended edit in them is caught too. It also fails on a file of
`UPSTREAM` that is edited or missing here, a file here that `UPSTREAM` does not have ("added:", say an
extra case under `contracts/panel/cases`, which the case replay would take
for the contract's; files the repository ignores, such as `node_modules`
and `coverage`, do not count), or the two `UPSTREAM` files naming
different commits.

The server's own choices, where the contract leaves them to a port:

- The built files are served by the panel itself, under
  `{panel path}/static/` (PHP publishes them to the app's
  `public/vendor/shieldon`).
- The shell has no Content-Security-Policy nonce option yet (PHP takes
  Laravel's Vite nonce); its only inline element is the shell's own
  `<style>`, as in PHP.
- The shell's alert above the mount point appears only when the build is
  missing (a checkout that never ran it), with the command that builds it;
  a wheel always holds the build, and there is no published copy to go
  stale.
- The frontend's words that name PHP or Laravel (the contract README's
  "The frontend's own words") are this port's on the pages served (see
  above).
- The audit log is the panel's own table, `panel_audit`
  (`SqlAuditLog`; `InMemoryAuditLog` on the `memory` database), made by
  `migrate`, with the columns of shieldon.go's and shieldon.js's table of
  the same name (the details as JSON in `before_json` and `after_json`),
  so a database the ports share holds one table each writes. The Audit
  page filters the actor by part of its recorded name, in any case, as
  PHP; on SQLite through a function `SqlAuditLog` registers
  (`shieldon_lower`, `str.lower()`), since SQLite's `LOWER()` folds ASCII
  letters only.
- A failure to write an audit record never fails the request, as PHP's
  `AuditTrail::write` reports a `Throwable`: it goes to the
  `shieldon.panel` logger at ERROR level, naming the event and the
  error's class only (never the record, nor the error's message, which
  a driver may fill with the values bound). A site that upgraded and has
  not run `shieldon migrate` since still signs in, and the log says why
  nothing is audited.
- Nothing prunes the audit log yet: PHP's `shieldon:prune --audit-days`
  (`audit.retention_days`) has no counterpart in `shieldon prune` or
  `PruneExpired` until a later stage; `AuditLog.prune(before)` is there
  for a scheduled job of your own. `InMemoryAuditLog` keeps the last
  10,000 entries (`InMemoryAuditLog(limit=...)`) and forgets the oldest
  past them, so failed sign-ins from many addresses cannot grow the
  process's memory without end.
- `getEdge`'s `trusted_proxy`, `listEdgeRanges`' `preset` and each
  edge's `active` name the edge given to `build(trusted_edge=...)` (the
  counterpart of `shieldon.trusted_proxies.preset`); null and false when
  the site gives a `VisitorFactory` of its own. The rules' `edge` status leaves the verified crawlers out of
  the exclusions (the panel looks no crawler up), as the PHP panel does
  when no lookup is cached.
- The pipeline the dashboard, the System page and the Rule components
  page show is the firewall's (`PanelOptions.pipeline`, the
  `RunningPipeline` that `build()` makes and `Setup.firewall()` runs):
  one `PipelineCatalog` (`shieldon.pipeline`, PHP's
  `Inspection\PipelineCatalog` with `PipelineLayout`'s rules) of the
  stages given to `build(stages=...)` in their default order (the PHP
  package's list by default), every built-in stage offered, and the
  components built in the panel (`ComponentRepository`: Core's
  `components` table, PHP's `shieldon_components`). The pages and the
  firewall read the same catalogue and the same settings
  (`SettingsLoader`), so the stages the dashboard lists are the stages
  the firewall runs. A stored order naming a stage this port does not
  have leaves it out, and the health checks say so. A panel given no
  pipeline arranges `PanelOptions.stages` on its own stores the same
  way, and its System page warns that it cannot tell whether the
  firewall runs them. When the last `Setup.firewall(pipeline)` call of
  the process that serves the panel gave an `InspectionPipeline` built
  in code, the System page warns that the stored order and switches do
  not apply to it (`RunningPipeline.bypass()`; a later
  `Setup.firewall()` clears it). Nothing of that is stored, so the panel
  cannot see a `Firewall(...)` built by hand, nor a
  `Setup.firewall(pipeline)` call made in another process or worker: its
  OK row says only what it knows ("the stored layout builds N stages,
  which Setup.firewall() runs"), and names those two cases as unseen.
- The firewall runs what the panel stores, as PHP's container does on
  each request: `RunningPipeline` reads the stored settings on every
  request (and, when any component is switched on, those rows alone:
  `ComponentRepository.only()`, `WHERE id IN (...)` in SQL), and
  rebuilds its stages only when they changed (a version over every
  stored setting and those components); a stage switched off is never
  built. There is no settings cache, so a change made through one
  process is in force in every other on its next request (PHP keeps the
  stored settings in its cache for `settings.cache_ttl`, refreshed on
  every change).
- `getPipeline` answers each built-in stage's description as Core words
  it (`StageDescription`), which differs from PHP's in four, where PHP
  names its commands, its Blade component and Laravel's session
  middleware (PORTING.md): `rule_list` ("on the Rules page or in code
  (BanIp, AllowIp)"), `honeypot` ("made by TrapGenerator and written by
  TrapFile"), `cookie` ("Needs CookieFilter.script()") and
  `multi_session` ("Needs the session_id reader given to Shieldon's
  middleware"). The contract marks `PipelineStage.description`
  `x-shieldon-ecosystem` (1.3.0): the case replay compares the
  description of a built-in or an app stage as any string and a
  component's as recorded (`own_descriptions` in
  `tests/fakes/panel_cases.py`). The page itself shows the frontend's
  own descriptions (above).
- `trialPipeline` builds the stages checked in memory as the firewall
  builds them (`RunningPipeline.build()`: Shieldon's own from the
  settings in force, an app's stage by its factory, `build(factories=...)`,
  or its class called with no argument); the honeypot without a trap
  file (`honeypot.file`) lets every request pass, as the stage does until
  the file exists. A ban the deciding stage asks for is reported, never
  stored. `getProbes` and `testProbe` read the probe catalogue the same
  builder makes.
- `testProbe`'s `route` comes from `PanelOptions.routes` (an
  `AppRoutes`, None when not given); `lookup` is always false, since this
  port's `AppRoutes` does not say whether a route looks a path up.
- `testEdgeProvider` builds the provider from the settings in force,
  switched on or not, and reads its list through `PanelOptions.edge_http`;
  a failure is a 200 with `ok` false and a message that never quotes a
  credential.
- The edge networks' ranges (`listEdgeRanges`, `getEdgeRanges`,
  `checkEdgeRange`) are read from `PanelOptions.edge_ranges`, the source
  the firewall reads too: `build()` gives `SqlEdgeRanges` on a database
  (one row per edge in `panel_files`, `edge-ranges.<edge>`, as PHP's
  `EdgeRangesStore` keeps them in its files table) and
  `InMemoryEdgeRanges` on the `memory` driver; `ShippedEdgeRanges(directory)`
  (`build(edge_ranges=...)`) keeps them in files instead, read again
  when a file changes. The page's edits (`addEdgeRanges`,
  `removeEdgeRanges`, `resetEdgeRanges`, `refreshEdgeRanges`) are in force
  on the next request: behind `build(trusted_edge=...)`,
  `Setup.visitors()` (`EdgeVisitors`) reads the edge's ranges on each
  request and builds a new `VisitorFactory.for_edge()` only when they
  changed. `SqlEdgeRanges` keeps what it read for a minute
  (`MEMORY_SECONDS`), so another server takes an edit within a minute, as
  PHP's store; a row that cannot be read or used falls back to the
  shipped ranges with the problem. Without a directory,
  `ShippedEdgeRanges` has nowhere to keep an edit, and it answers 502
  saying so.
- A change that the edge should see (`edge.sync_on_change` on and a
  driver on: a rule pushed, a ban lifted, the allow list or the `edge.*`
  settings changed) runs the sync in the same request, where PHP queues
  a job; a sync that fails is logged and the change kept. A permanent
  ban or an escalation the firewall makes on a visitor's request
  (`Setup.firewall()`) starts the same sync in a thread of its own, one
  waiting at a time, so the visitor never waits for the providers
  (PHP's `QueueEdgeSync` hears the firewall's events too). Every sync,
  the panel's, the firewall's and the scheduled `shieldon edge-sync`
  (`Setup.sync_edge()`), is `EdgeSyncs` on the settings in force: the
  drivers, the credentials the panel sealed (opened with
  `panel.secret_key`), `edge.dry_run`, `edge.max_entries`,
  `edge.never_block`, and the crawlers `TrustedBotRule` verified kept off
  when `edge.skip_trusted_bots` is on and its stage runs.
- Every setting the Settings page stores is read where it applies, on
  the next request or run, with nothing restarted (PHP's service
  provider reads them per request the same way): the stages' own when
  the pipeline is rebuilt (`RunningPipeline`); `bans.temporary_seconds`
  (None: no temporary ban) and `ipv6_prefix` by `Setup.firewall()` on
  each blocked request; `captcha.driver` by `Setup.guard()`, among the
  CAPTCHAs given to `build(captchas=...)` (the Settings page offers and
  accepts only those; none given, none); `pages.show_reason` and
  `pages.contact_url` by the `DefaultPages` of `Setup.guard()`;
  `logs.retention_days` by `Setup.prune()` and `shieldon prune`;
  `notifications.events` by `Setup.ban_alerts()`; the `edge.*` settings
  by every sync. `tests/middleware/test_settings_in_force.py` changes
  each through the panel's API and checks it on the next request, and
  fails when a setting is added that nothing there covers.
  `getEdgeBlocklist`'s `sync_queued` is always false: nothing is queued.
- The changes of the pipeline (`arrangePipeline`, `resetPipeline`, the
  components) are made one at a time in a process (a lock), with the
  version check PHP makes (409 `stale` for a page that read an older
  pipeline); two processes may still interleave between the check and
  the write, where PHP holds a database lock.
- The last Owner cannot be demoted or deleted; PHP holds the Owners'
  rows locked meanwhile, this port checks and then writes, so two Owners
  removing each other at the same moment can both pass.
- The System page (`getSystem`) reports this port's runtime: Shieldon's
  and Python's versions, the server interface (ASGI, WSGI), the panel's
  path, secret key and idle sign-out; the features in force; the
  `SHIELDON_*` variables `ShieldonConfig` reads, with their values (a
  secret only as set or not); where the counters, the rules, the log and
  the settings are kept; and the health checks of `Doctor` (each store
  readable, else `shieldon migrate`; the settings; the pipeline; the
  panel's files and sign-in, else `shieldon admin create`; each edge
  firewall, asked for its list only by `runNetworkChecks`). It has no
  rows for Laravel's debug mode, cached routes or configuration, the
  queue, the REST API or the MCP server.
- The CSRF token is read from the `X-CSRF-TOKEN` header only (Laravel
  also takes a form's `_token` field and the `X-XSRF-TOKEN` cookie, which
  the frontend never sends). A request that does not expect JSON gets an
  HTML 419 page.
- A right password for an account with two-factor authentication on signs
  the session out of any account it was signed in as, while the code is
  awaited (PHP keeps the earlier sign-in meanwhile); confirming the
  password (sudo mode) moves the session to a new id too.
- Only a JSON body is read (`Content-Type` `application/json` or
  `+json`); the frontend sends nothing else.
- The uploaded logo (`uploadLogo`, a `multipart/form-data` body with the
  file under `logo`) is kept by `PanelOptions.logo`:
  `InMemoryLogoStore` by default, `SqlLogoStore(db)` (the `panel.logo`
  row of `panel_files`, which `build()` gives on a SQL database) for
  every process. Its bytes are checked as they are uploaded and again as
  they are read (`Logo.from_bytes()`).
- One case's answer differs from PHP's on purpose:
  `updateSettings`'s step 2 (`getDashboard` right after the change)
  shows the CAPTCHA driver saved, where PHP's recording shows the one
  before (its settings are cached for the rest of the request). The
  replay corrects that one field (`UPSTREAM_SLIPS` in
  `tests/fakes/panel_cases.py`), to be dropped when the contract is
  recorded again.

## Mounting the panel

The simplest way is `build(config)` from the configuration (README,
"Choosing the storage") and its `asgi_panel()`, `wsgi_panel()` or
`panel_options()`: the panel then gets the firewall's own rules,
log, settings, edge state and pipeline (`Setup.pipeline`, which
`Setup.firewall()` runs), and the audit log in the database. Put
together by hand, give it the same stores the middleware writes, and
the firewall's `RunningPipeline` as `pipeline`:

```python
import sqlite3

from shieldon.panel import AsgiPanel, PanelOptions, WsgiPanel
from shieldon.panel.stores import (
    PanelSchema,
    SqlAccountStore,
    SqlAuditLog,
    SqlLimitStore,
    SqlSessionStore,
)
from shieldon.storage.sql.database import Database

db = Database(sqlite3.connect("/var/lib/myapp/panel.sqlite", check_same_thread=False))
PanelSchema(db).create()  # the panel's tables; safe on every start

options = PanelOptions(
    secret_key="...",  # 32 characters or more, from your secrets, never in code
    accounts=SqlAccountStore(db),
    sessions=SqlSessionStore(db),
    limits=SqlLimitStore(db),
    audit=SqlAuditLog(db),  # without it, the audit log is in memory only
    # The firewall's own stores, or the pages show an empty firewall:
    # rules=SqlRuleRepository(firewall_db), logs=..., settings=..., edge_state=...,
    # and the firewall's pipeline, so the pages show what it runs: pipeline=setup.pipeline
)

asgi = AsgiPanel(options)  # Starlette / FastAPI: app.mount("/shieldon", asgi)
wsgi = WsgiPanel(options)  # Werkzeug: DispatcherMiddleware(app, {"/shieldon": wsgi})
```

Either app finds the panel's path in the request's whole path
(`root_path` and `path` in ASGI, `SCRIPT_NAME` and `PATH_INFO` in WSGI),
so it works mounted at that path or served alone, and answers 404 outside
it. `Panel.handle(PanelRequest)` answers a plain request for any other
server. Every store `PanelOptions` takes, and `PanelSchema`, can be
imported from `shieldon.panel.stores`. The ASGI app runs each request in a worker thread, as the
middleware does; it answers the lifespan protocol and refuses WebSockets.

`PanelOptions` takes keyword arguments only, so options added later never
shift the others:

| Option | Default | What it is |
| --- | --- | --- |
| `secret_key` | (required) | At least 32 characters. The sessions are kept under the HMAC-SHA256 of their ids with it, so the session store's contents let no one in, and the TOTP secrets are sealed with it (`PanelSecretBox`). Changing it ends every session, and every account's second factor must then be set up again. |
| `accounts` | (required) | The `AccountStore`: `SqlAccountStore(db)` (on `sqlite3.connect(path)`, the file store), `InMemoryAccountStore()` for tests. |
| `sessions` | `InMemorySessionStore()` | The `SessionStore`; `SqlSessionStore(db)` in production and whenever several processes serve the panel, or `CacheSessionStore(cache)` on a cache they share. The in-memory store keeps at most 10,000 sessions (`InMemorySessionStore(limit=...)`): past that it forgets the guest session written longest ago (a signed-in one only when no guest is left), and it drops expired sessions at most once a minute. Every page a guest opens starts a session, so put the firewall or a rate limit in front of a public panel. |
| `limits` | `InMemoryLimitStore()` | The counters of the sign-in throttle and of the routes' rate limits; `SqlLimitStore(db)` whenever several processes serve the panel, or each counts only its own share. Each hit is one atomic upsert; ended windows are deleted at most once a minute (`prune(now)`, which a scheduled job may also call). |
| `two_factor_policy` | `InMemoryTwoFactorPolicyStore()` | The roles that must use two-factor authentication (none by default); `SqlTwoFactorPolicyStore(db)` keeps them. An account of such a role without it signs in to the `two_factor_setup` state and may only set it up. Owners change it from the Users page (`updateTwoFactorPolicy`). |
| `audit` | `InMemoryAuditLog()` | The audit log (`AuditLog`: `record(AuditRecord)`, `query(AuditQuery)`, `count()`, `prune(before)`): every sign-in, sudo confirmation, failed password or code, sign-out and change to an account's own password or second factor, never a secret; the Audit page reads it back. `SqlAuditLog(db)` keeps it in `panel_audit` (`PanelSchema`); `NoAudit()` keeps nothing. The in-memory log keeps the last 10,000 entries (`InMemoryAuditLog(limit=...)`). A store that fails to write is logged (`shieldon.panel`), never fails the request. |
| `rules`, `logs`, `settings`, `edge_state`, `components` | in memory | The firewall's stores the pages read: the same `RuleRepository`, `LogRepository`, `SettingsRepository`, `EdgeStateRepository` and `ComponentRepository` the middleware writes (`SqlRuleRepository(db)` and the rest). A panel in memory shows nothing the firewall did. |
| `edge_ranges` | `ShippedEdgeRanges()` | Where the edge networks' published ranges are read and the page's edits kept (`EdgeRangesSource`); `build()` gives `SqlEdgeRanges(db, clock)` on a database and `InMemoryEdgeRanges()` on `memory`. `ShippedEdgeRanges(directory)` keeps them in files there. |
| `trusted_edge` | None | The edge the client's address is read behind (`build(trusted_edge=...)`), which the Edge firewalls page names. |
| `captcha_drivers` | None (all six) | The CAPTCHA drivers the site gives (`build(captchas=...)`): the only ones `captcha.driver` may name. |
| `events` | None | The site's event dispatcher, told of every change the panel makes, after the edge sync. |
| `routes` | `None` | The app's own routes (`AppRoutes`), which the probes stage lets through; the probe tester says which one answers a path. |
| `static_settings` | `{}` | The firewall's configuration (the settings' static layer), over the panel's `DEFAULT_SETTINGS`; what is stored in `settings` goes over both. |
| `schema` | `SettingsSchema.defaults()` | The settings' schema, with the panel's `approval_requested` alert event added. |
| `pipeline` | `None` | The firewall's `RunningPipeline` (`Setup.pipeline`; `build()` sets it). The pages then show the stages the firewall runs, read the settings and the components through it, and the tester builds stages as it does; `settings`, `static_settings`, `schema`, `components`, `stages` and `factories` are not read. Without it the panel arranges `stages` on its own, and the System page warns that it cannot tell whether the firewall runs them. |
| `stages`, `factories` | the PHP package's default list, none | For a panel given no `pipeline`: the stages in their default order and their factories, as `PipelineCatalog` (and `build()`) takes them. |
| `edge_http` | `UrllibEdgeHttp()` | The HTTP client of the edge firewalls, called only by the System page's network checks and the Edge firewalls page's provider test. |
| `secret_box` | `PanelSecretBox(secret_key)` | Opens the edge credentials stored sealed in `settings`. |
| `system` | `SystemFacts()` | What the System page says of the configuration (its drivers and variables); `build()` fills it. |
| `logo` | `InMemoryLogoStore()` | The uploaded logo's `LogoStore`; `SqlLogoStore(db)` keeps it for every process (`build()` gives it on a SQL database). |
| `logo_url` | `None` | The logo to show when none was uploaded: an http(s) URL, or a path from the site's root. Anything else is ignored. |
| `path` | `/shieldon` | The panel's path: `/` and segments of letters, digits, `.`, `_`, `~`, `-`; never empty. |
| `session_minutes` | `30` | Minutes without a request after which a sign-in ends. |
| `secure_cookie` | `True` | Send the session cookie over HTTPS only; `False` only for plain-HTTP development. |
| `cookie_name` | `shieldon_session` | The session cookie's name (the contract's `session` security scheme, `x-shieldon-ecosystem`). |
| `visitors` | `VisitorFactory()` | Reads the client's address, trusted proxies included, as the firewall does: give it the middleware's `VisitorFactory`. |
| `app_name` | `Shieldon` | The site's name, the alt text of a custom logo (`ShellBootstrap.appName`). |
| `locale` | `en` | The language the shell starts in (`PanelLocale`, or its value such as `"zh_TW"`), until the frontend takes the one picked. |
| `clock` | `SystemClock()` | The clock, frozen in the tests. |
| `hasher` | `PasswordHasher()` | How new passwords are hashed: 600,000 iterations. It takes 1 to 10,000,000; a count below 600,000 is for tests only, since every new password is then cheaper to guess (stored hashes with more are kept, never rehashed lower). |

## Where it is stored

The panel's accounts, two-factor policy, rate limits and sessions are kept
where the configuration says, as the firewall's rules and logs are
(`shieldon.config`, the README's "Choosing the storage"):

```python
from shieldon.config import ShieldonConfig, build

shieldon = build(
    ShieldonConfig.from_mapping(
        {
            "database": {"driver": "sqlite", "path": "/var/lib/myapp/shieldon.sqlite"},
            "panel": {"secret_key": settings.SHIELDON_PANEL_KEY, "path": "/shieldon"},
        }
    )
)
shieldon.migrate()  # the firewall's tables and the panel's; safe on every start
asgi = shieldon.asgi_panel()  # or shieldon.wsgi_panel(); shieldon.panel is the PanelOptions
```

| Store | Where, by the configuration |
| --- | --- |
| Accounts, two-factor policy, rate limits, audit log | `database`: `panel_users`, `panel_files`, `panel_limits` and `panel_audit` (`SqlAccountStore`, `SqlTwoFactorPolicyStore`, `SqlLimitStore`, `SqlAuditLog`) on `sqlite`, `mysql` and `pgsql`; in the process on `memory`. |
| The firewall's rules, log, settings, edge state and components | `database`, the same stores the firewall uses (the README's "Choosing the storage"); the components in `components` (`SqlComponentRepository`). |
| Sessions | `panel.sessions.driver`: `database` (`panel_sessions`, `SqlSessionStore`) by default, `cache` (`CacheSessionStore` on `panel.sessions.cache`, any `Cache` such as a Redis adapter: one entry per session, its TTL the session's end) or `memory` (`InMemorySessionStore`, the default on the `memory` database). `database` means wherever `database.driver` keeps things: in the process on `memory`. |

Which one fits depends on what shares the panel:

| Where | Database | Panel sessions |
| --- | --- | --- |
| One process (tests, demos) | `memory` | `memory` |
| Several processes on one server (`gunicorn -w 4`) | `sqlite`, `mysql`, `pgsql` | `database` |
| Several servers | `mysql`, `pgsql` | `database`, or `cache` on a shared Redis |

`memory` is per process: under `gunicorn -w 4` each worker has its own
accounts and sessions, so a sign-in on one is unknown to the next.
`sqlite` is one file on one host: its processes share it, other servers
cannot.

The `panel` keys are `PanelOptions`' (`secret_key`, `path`,
`session_minutes`, `secure_cookie`, `cookie_name`, `app_name`, `locale`,
`logo_url`), checked the same way, a refused one named
(`panel.path: ...`); `SHIELDON_PANEL_SECRET_KEY`, `SHIELDON_PANEL_PATH`,
`SHIELDON_PANEL_SESSION_MINUTES` and `SHIELDON_PANEL_SESSIONS_DRIVER` fill
in what the configuration leaves out. Without a secret key the panel is
not served (`asgi_panel()` raises `ConfigError` naming
`panel.secret_key`), and `shieldon admin` still works. `build()` takes
the options a configuration cannot hold: `visitors` (the middleware's
`VisitorFactory`), `audit`, `hasher`, `clock`, `static_settings` (the
firewall's configuration the pages show) and `routes` (the app's own
routes). Making the stores yourself
and passing them to `PanelOptions` (above) stays the way for anything
else.

## Routes

Each contract operation the panel serves is a row of
`shieldon.panel.routes.ROUTES`: its method, the contract's path (with a
pattern for each path parameter), its `operationId`, its handler and its
`x-shieldon-*` fields (`auth`, `permission`, `sudo`, `state_changing`,
`throttle`). `Panel` matches a request against the table (404 for a path
no row has, 405 with `Allow` for a method none of its rows takes) and runs
the row's guard before its handler. `tests/panel/test_routes.py` holds the
table to `contracts/panel/openapi.json` both ways: every row is an
operation with the same fields, and every operation outside `/api` has a
row, and every operation but the REST API's keys and docs and the
approvals, which come with the REST API. Every row
goes through the same guards, in this order (Laravel's middleware order
in the PHP package): the CSRF token for every method but GET and HEAD
(419), `auth` (a guest gets 401 or the redirect; on a `signed_in` route an
account that must set up two-factor authentication first gets 403
`two_factor_setup` on a JSON request), each `permission` (403 `forbidden`
naming the one missing), `sudo` (423 `confirm`), then the `throttle`: by
client address, the operations of one `bucket` counted together, every
request counted, `X-RateLimit-Limit` and `X-RateLimit-Remaining` on each
answer and 429 `Too Many Attempts.` past the limit. A later stage adds an
operation as a row and a handler; the guards come with the row.

The accounts' SQL table is `panel_users` (`shieldon_panel_users` with the
default prefix), not `users`: the PHP package's Laravel migration makes
`shieldon_users`, and a Python app and a PHP app may share one database.
The two never read or write each other's accounts.

## Accounts and passwords

An account (`Account`) has an id, a username (stored and found in lower
case: 2 to 64 letters, digits, `.`, `_`, `@`, `-`, starting with a letter
or a digit), a display name (at most 100 characters), a role and its
permissions (`shieldon.enums.role.Role`, `shieldon.access.permissions`:
an Owner holds every permission, only an Owner the `users:*` ones), whether
its second factor is on, the last sign-in's time and address, and when it
was created. `Accounts` holds the rules (`create`, `set_password`,
`attempt`...), an `AccountStore` keeps them: the password hash and the
second factor's sealed secret, recovery-code hashes and last time step come
out only through the methods named after them.

Passwords have 12 to 256 characters and are kept as
PBKDF2-HMAC-SHA256 in a PHC string the three Shieldon ports share:

    $pbkdf2-sha256$i=<iterations>$<16-byte salt, base64>$<32-byte key, base64>

(standard base64 without padding), 600,000 iterations by default, a random
salt per hash, checked in constant time. A hash keeps its own count, so an
older one still checks; at the next sign-in a hash with fewer iterations
than the hasher's is hashed again with the current count. A hash with more
is kept as it is, so a hasher set lower by mistake never weakens the hashes
already stored. The shared test vector: `correct horse battery staple`, salt
bytes `0x00..0x0f`, 600,000 iterations, gives
`$pbkdf2-sha256$i=600000$AAECAwQFBgcICQoLDA0ODw$7xdxRO7JQgy8EJPSqLNEqSvFBtDU7JwCjdGfgyTYweY`.

## Sessions

Every page and the logo open a session when the request has none: the
cookie (`HttpOnly`, `SameSite=Lax`, `Path={panel path}`, `Secure` unless
`secure_cookie` is off) holds only a random id of 32 bytes; the store keeps
the session under its HMAC, with the CSRF token (30 random bytes) and, once
signed in, the account, its password's fingerprint and the times of the
last request and the last confirmation. A session lives two hours after its
last request (Laravel's default, which the PHP package uses); a sign-in
ends after `session_minutes` without a request, when the password changes
and when the account is gone. The session moves to a new id on signing in
(the password step too), confirming the password (sudo mode), changing
one's password and signing out, which also gives a new CSRF token.

A guest asking for a page or the logo is sent to `{panel path}/login`
(302), or gets 401 `{"message": "Unauthenticated.", "reason":
"unauthenticated"}` on a request that expects JSON (Laravel's
`expectsJson()`). The login page is open to anyone. Every answer carries
`X-Frame-Options: DENY` and `Content-Security-Policy: frame-ancestors
'none'`; the shell `Cache-Control: no-store, private` and `X-Robots-Tag:
noindex, nofollow`.

## Signing in

As the contract's "Signing in" says, and as the PHP panel does it:

- `POST /api/auth/login` checks the password (a username that does not
  exist costs the same hash check, and gets the same answer); with
  two-factor authentication on, the session is `two_factor` for 5
  minutes, until `POST /api/auth/two-factor` takes the app's code or a
  recovery code. Signing in records the time and the client address
  (`last_login_at`, `last_login_ip`).
- TOTP is RFC 6238 (SHA-1, 30 seconds, 6 digits, the step before and
  after accepted, each step used once), with a 160-bit secret in base32,
  `shieldon.auth.totp` from Core. Its otpauth URI names the issuer
  `Shieldon`, or `Shieldon (<app_name>)` when `app_name` is another, as
  PHP names it after the Laravel app. Recovery codes are ten, `xxxxx-xxxxx`
  from an alphabet without look-alikes, single use, kept as SHA-256 hashes
  (`shieldon.auth.recovery_codes`); they are shown once.
- The TOTP secret is sealed with `PanelSecretBox`: the standard library
  has no cipher, so it is encrypt-then-MAC on HMAC-SHA256 alone (two keys
  derived from `secret_key`, a random 16-byte nonce, HMAC-SHA256 in
  counter mode as the key stream, an HMAC-SHA256 tag checked in constant
  time first). A secret sealed with another key reads as no second factor.
- Sudo mode: signing in, or `POST /api/auth/confirm` with the password or
  a code, holds for 15 minutes.
- The sign-in throttle is the contract's table (`LoginThrottle`): wrong
  passwords 5 a minute by username and address and 20 by address; wrong
  codes (and passwords at `confirm` and `PUT /api/account/password`) 5 a
  minute by account and address and 15 in 15 minutes by account; 429 with
  `reason` `throttled`, `retry_after` and `Retry-After`. The counters are
  kept under the SHA-256 of their keys, never an address or a username in
  clear.
- Validation errors are Laravel's 422: the first message, "(and N more
  errors)", and the messages by input (`username`, `password`, `code`,
  `current_password`, `two_factor`).

## The `shieldon admin` command

The only way to create the first Owner: the panel has no sign-up page, and
the contract has no setup flow. The accounts are in the configured
database (see "Where it is stored" above): a configuration file
(`--config FILE`), a SQLite file (`--database PATH`), or the environment
variables (`SHIELDON_DB_DRIVER`, `SHIELDON_DB_PATH`, `SHIELDON_DB_PREFIX`);
the command creates the tables it needs:

```bash
shieldon admin create ada --name "Ada Lovelace" --database panel.sqlite   # an Owner by default
shieldon admin create vera --role viewer --database panel.sqlite          # owner, admin, operator, viewer
shieldon admin password ada --database panel.sqlite                       # a new password; its sessions end
shieldon admin list --config /etc/myapp/shieldon.json                     # the app's own configuration
SHIELDON_DB_PATH=panel.sqlite shieldon admin list                         # or the environment's
echo "$PASSWORD" | shieldon admin create ci --password-stdin --database panel.sqlite
shieldon migrate --config /etc/myapp/shieldon.json                        # every table, the firewall's too
python -m shieldon admin list --database panel.sqlite                     # the same, without the script
```

`--database` and `--prefix` win over the file, and the file over the
environment, key by key, before anything is checked: a value they replace
is never read, so `SHIELDON_DB_DRIVER=mysql shieldon admin list --database
panel.sqlite` works on the file. The command uses neither the counters
nor the panel's sessions, and ignores `counters` and `panel.sessions`
(a `cache` driver there, set for an app that gives its Redis cache in
code, does not stop it). `SHIELDON_DATABASE`, from earlier versions, is
no longer read: the command says so and names `SHIELDON_DB_PATH`. Only `create` and `migrate` make a SQLite file that does not
exist, readable by its owner alone (mode 0600: it holds password hashes
and sessions); `password` and `list` refuse a path where there is no
file, so a mistyped path is reported rather than answered with an empty
database. The `memory` driver is refused: it would keep nothing. `run()`
refuses `admin` on it too (exit status 2), and `migrate` there says it has
no table to create.

Passwords are asked twice without echo, or read from one line of standard
input with `--password-stdin`; they are never shown. On a terminal, a
missing username is asked for. `--prefix` names the tables' prefix
(`shieldon_`). The command cannot open a MySQL or PostgreSQL connection:
a site on one runs the same commands from a script of its own, with the
configuration its app builds (`shieldon.cli.main.run(argv, config)`):

```python
# shieldon_admin.py: python shieldon_admin.py migrate, python shieldon_admin.py admin create ada
import sys

from shieldon.cli.main import run

from myapp.shieldon import config  # a ShieldonConfig holding database.connection

raise SystemExit(run(sys.argv[1:], config))
```

`run()` takes the configuration as it is, counters and sessions included,
and closes only a SQLite file it opened: a connection a
`database.connection` function opened stays open, as the application's.

`run_admin(argv, accounts)` (`shieldon.cli.admin`) still runs `admin` on
an `Accounts` of your own, for a store the configuration does not make.

## The contract's runtime fields

The fields the contract marks `x-shieldon-ecosystem` take this port's
values:

| Field | Here |
| --- | --- |
| `ShellBootstrap.appName` | `PanelOptions.app_name`, sent as it is (`Shieldon` when blank, as PHP) |
| The session cookie's name | `PanelOptions.cookie_name`, `shieldon_session` |
| Commands | `shieldon admin ...` (`python -m shieldon admin ...`) |
| Configuration keys | `PanelOptions` fields (above), or `ShieldonConfig`'s `panel` keys and `SHIELDON_PANEL_*` ("Where it is stored"); the command reads the same configuration |
| Runtime | Python 3.12 or later, no dependency |

## Tests

`tests/panel/` and `tests/cli/` cover the server at 100%, with every store
contract run on the in-memory and SQL stores (and the cache store, for sessions). `tests/panel/test_contract_cases.py`
replays, as the contract README's "Replaying the cases" says, every case
whose steps all call an operation served so far: 350 of them, the screen
cases of the Login, Account, Dashboard, Rules, Logs, Audit, Users,
Settings, System, Edge firewalls, edge blocklist, edge ranges and Rule
components pages included. Each runs on a fresh panel loaded
from `seed.json` (the accounts, their hashed passwords, sealed secrets and
hashed recovery codes, and `two_factor_policy`; the rules; the 360 log
entries, ids 1 to 360; the 27 audit entries, so the actor's sign-in is
28; the stored settings with the Cloudflare token sealed and the
pipeline's; the edge's last sync; the two components, ids 1 and 2; a fake Cloudflare holding
`edge.cloudflare.items`), the clock
frozen at its `now` and moved only by `advance`; the actor signs in
through the API (password, then the TOTP code at the clock's time; 20
minutes earlier for `sudo` false); requests carry the latest CSRF token
and fill `<capture:...>` and `<totp:...>`; answers are compared by the
README's header rules (`content-security-policy` as the sorted set of
every such header's policies) and placeholders, and checked against
`openapi.json` (a documented status, a body that fits its schema, with
the README's subset of JSON Schema: `tests/fakes/json_schema.py`).

Each panel of the replay (and of the screenshots' server) is given the
firewall's pipeline on the same stores (`tests/fakes/panels.py`,
`running_pipeline()`), as `build()` gives it. `tests/middleware/test_pipeline_in_force.py`
sends real requests through the WSGI and ASGI middleware of a
`build()` setup and changes what is stored through `ArrangePipeline`
and `UpdateSettings`, with the same firewall object: a stage switched
off lets the next request through and switched on blocks it again; two
deciding stages reordered change the decision; a component switched on
decides and switched off does not; two setups ("processes") on one SQL
database (a SQLite file, and MySQL and PostgreSQL when
`tests/fakes/databases.py` has them) see each other's changes on the next
request; a stage switched off never has its factory called and an
unchanged state builds nothing; `getPipeline` and the dashboard list the
stages the firewall ran; and a pipeline built in code runs as given
while the System page warns.

A few cases of these operations also call the REST API's, and the test
lists them with what they need (`LATER`); it fails when another case of a
served operation is not replayed, so no case is ever skipped. They are
replayed up to their first later step (`deleteUser--keys` lists the API
keys after, the API keys, API docs and approvals screen cases need their
pages' API).

`tests/middleware/test_panel_writes_in_force.py` makes the changes the
way the pages do, over HTTP to the panel `build()` gives (signed in with
the password, the session cookie and the CSRF token), and sends a
visitor's request through the WSGI and ASGI middleware of
`Setup.firewall()` after each: `user_agent` switched off on the Rule
components page lets `AhrefsBot` through, and the pipeline's reset
blocks it again; the bot list emptied on the Settings page lets it
through, and "Use config value" (`forget`) blocks it again; a ban made
on the Rules page blocks the address, changed to an allow lets it
through, deleted puts it back to the stages; a component made in the
panel decides once switched on and no more once deleted; a change
without the CSRF token is refused and changes nothing.

## Screenshots

```bash
scripts/panel-screenshots.sh     # the pages served, against contracts/panel/screenshots
```

starts `scripts/panel_dev_server.py` (the WSGI panel on `127.0.0.1`, the
seed loaded as the case replay loads it, the clock frozen at its `now`,
CSRF on), runs `scripts/panel-screenshots.mjs --base-url` against it and
compares with the committed baselines: Login, Login--mobile, Account,
Dashboard, Dashboard--mobile, Rules, Rules--mobile, Logs, Audit, Users,
Settings, System, Edge, EdgeBlocklist, EdgeRanges and Components, 0 differing pixels outside the contract's
allow-list in the Chromium `browser.json` names (159.0.8154.112). System
is allow-listed whole (each port's runtime) and shows this port's words.
In another Chromium build add `--fuzzy`, or compare with the harness's
mock taken in the same browser (see the contract README). The harness
checks the sign-in from the newest entry of `GET /api/audit`, which the
panel answers from its audit log. Each later stage adds its pages
(`PAGES=Login,Account,...`).

## Updating from the PHP repository

```bash
scripts/panel-diff.sh            # what changed upstream since UPSTREAM, and whether the copy here was edited
scripts/panel-diff.sh 3.x --stat
```

The PHP repository is `$SHIELDON_PHP_SOURCE`, or `../shieldon`. To take a
change over, follow the contract README's "Updating from the PHP
repository": read `contracts/panel/CHANGELOG.md`, copy `contracts/panel`,
`resources/panel` and the harness again from the new commit (leaving out
the files above, and keeping the port's `vite.config.ts` changes), copy
`docs/3.x/openapi.json` to `resources/panel-fixtures/rest-openapi.json`,
write the new hash to both `UPSTREAM` files, run `scripts/panel-check.sh`
and `scripts/check.sh`, and commit the build.
