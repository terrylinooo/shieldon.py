# The admin panel

`shieldon.panel` serves the Shieldon admin panel: the PHP package's React
frontend, unchanged, and the server side of the panel contract
(`contracts/panel`). The panel lives in the same package as the firewall;
it shares no account, session or data with a PHP install.

This is a preview, built in stages:

| Stage | What it serves | Status |
| --- | --- | --- |
| P1a | The frontend copied, built and bundled; the HTML shell of every page (`getLoginPage`, `getShellHome`, `getShellPage`), the built files, the logo (`getLogo`); accounts, passwords, sessions; the `shieldon admin` command | done |
| P1b | Signing in and out (`getSession`, `login`, `verifyTwoFactor`, `logout`), sudo mode (`confirmPassword`), the account (`getAccount`, `changePassword`, `beginTwoFactor`, `confirmTwoFactor`, `regenerateRecoveryCodes`, `disableTwoFactor`); the CSRF check, the sign-in throttle, the routes' rate limits; the Login and Account screenshots | done |
| later | The other screens' API, logo upload, the REST API and the MCP server, the frontend's words about PHP | |

## What is where

| Path | What it is |
| --- | --- |
| `resources/panel/` | The frontend (React 19, TypeScript, Tailwind 4, Vite), copied from the PHP repository's `resources/panel` at `UPSTREAM`, with its tests, configuration and lock file. This port maintains its copy; the differences are listed below. |
| `resources/panel/UPSTREAM`, `contracts/panel/UPSTREAM` | The PHP commit both were copied from (`0d0cfba`, full hash), one line. |
| `contracts/panel/` | The panel contract, copied verbatim (`openapi.json`, `README.md`, `seed.json`, `cases/`, `screenshots/`...). Never edited here: a change to it is made in the PHP repository first. |
| `scripts/panel-screenshots.mjs`, `scripts/panel-screenshots.test.mjs` | The contract's screenshot harness and its tests, copied verbatim. |
| `resources/panel-fixtures/rest-openapi.json` | The PHP repository's `docs/3.x/openapi.json` at `UPSTREAM`, which one frontend test reads (see below). |
| `src/shieldon/panel/static/` | The build (`npm run build`), committed and shipped in the wheel and the sdist: nobody installing the package needs Node. |
| `src/shieldon/panel/` | The server: `Panel`, `AsgiPanel`, `WsgiPanel`, `PanelOptions`, the routes, the accounts, sessions, sign-in (`auth/`), rate limits (`limits/`), the audit hook (`audit/`), the API's handlers (`api/`) and the logo. |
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
needed because the PHP repository holds files this one does not:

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

- Kept as upstream wrote them, though they do not hold here:
  `resources/panel/package.json`'s `description` and
  `resources/panel/README.md` say the build goes to `../../public` (the
  PHP package's); here it goes to `src/shieldon/panel/static`, as
  `vite.config.ts` says. They stay unedited so the copy keeps matching
  `UPSTREAM`.

`scripts/panel-diff.sh` lists exactly these as "differs on purpose" and
fails on any other difference: a file of `UPSTREAM` that is edited or
missing here, a file here that `UPSTREAM` does not have ("added:", say an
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
  "The frontend's own words") are unchanged; none is on the login or
  account pages. A later stage settles them.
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
- The logo store is `NoLogoStore` (no logo) until uploading arrives:
  `GET /logo` answers 404, and the shell's `LogoState` is Shieldon's own
  logo, or `PanelOptions.logo_url`. A `LogoStore` of your own (`get()`)
  serves one meanwhile, with the contract's headers.

## Mounting the panel

```python
import sqlite3

from shieldon.panel import AsgiPanel, PanelOptions, WsgiPanel
from shieldon.panel.stores import PanelSchema, SqlAccountStore, SqlLimitStore, SqlSessionStore
from shieldon.storage.sql.database import Database

db = Database(sqlite3.connect("/var/lib/myapp/panel.sqlite", check_same_thread=False))
PanelSchema(db).create()  # the panel's tables; safe on every start

options = PanelOptions(
    secret_key="...",  # 32 characters or more, from your secrets, never in code
    accounts=SqlAccountStore(db),
    sessions=SqlSessionStore(db),
    limits=SqlLimitStore(db),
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
| `two_factor_policy` | `InMemoryTwoFactorPolicyStore()` | The roles that must use two-factor authentication (none by default); `SqlTwoFactorPolicyStore(db)` keeps them. An account of such a role without it signs in to the `two_factor_setup` state and may only set it up. Owners change it from the Users page, a later stage; until then `put()` on the store. |
| `audit` | `NoAudit()` | Where the audit events go (`PanelAudit.record(AuditRecord)`): every sign-in, sudo confirmation, failed password or code, sign-out and change to an account's own password or second factor, never a secret. The audit log that keeps and shows them is stage P3; until then `PanelAudit` is a preview interface, which may gain a way to read the records back. |
| `logo` | `NoLogoStore()` | The uploaded logo's `LogoStore`. |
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
| Accounts, two-factor policy, rate limits | `database`: `panel_users`, `panel_files` and `panel_limits` (`SqlAccountStore`, `SqlTwoFactorPolicyStore`, `SqlLimitStore`) on `sqlite`, `mysql` and `pgsql`; in the process on `memory`. |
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
`VisitorFactory`), `audit`, `hasher`, `clock`. Making the stores yourself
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
row, and every operation of `/api/auth` and `/api/account` too. Every row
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
whose steps all call an operation served so far: 76 of them, the Login
and Account page cases (`getLoginPage--screen-login`,
`getShellPage--screen-account`) included. Each runs on a fresh panel
loaded from `seed.json` (the accounts, their hashed passwords, sealed
secrets and hashed recovery codes, and `two_factor_policy`), the clock
frozen at its `now` and moved only by `advance`; the actor signs in
through the API (password, then the TOTP code at the clock's time; 20
minutes earlier for `sudo` false); requests carry the latest CSRF token
and fill `<capture:...>` and `<totp:...>`; answers are compared by the
README's header rules (`content-security-policy` as the sorted set of
every such header's policies) and placeholders, and checked against
`openapi.json` (a documented status, a body that fits its schema, with
the README's subset of JSON Schema: `tests/fakes/json_schema.py`).

Eighteen cases of these operations also call a later stage's, and the
test lists them with what they need (`LATER`); it fails when another case
of a served operation is not replayed. They are replayed up to their
first later step (`confirmPassword` needs `createUser`, `logout`
`getDashboard`, `verifyTwoFactor--recovery-code` `listAudit`, the other
pages' screen cases their pages' API; `disableTwoFactor--required` starts
with `updateTwoFactorPolicy`).

## Screenshots

```bash
scripts/panel-screenshots.sh     # Login, Login--mobile and Account, against contracts/panel/screenshots
```

starts `scripts/panel_dev_server.py` (the WSGI panel on `127.0.0.1`, the
seed loaded as the case replay loads it, the clock frozen at its `now`,
CSRF on), runs `scripts/panel-screenshots.mjs --base-url` against it and
compares with the committed baselines: 0 differing pixels in the
Chromium `browser.json` names (159.0.8154.112), no allow-list entry
needed. In another Chromium build add `--fuzzy`, or compare with the
harness's mock taken in the same browser (see the contract README). The
harness checks the sign-in from the newest entry of `GET /api/audit`, a
stage P3 operation: until then the development server answers that one
request itself, from the panel's audit records (`PanelOptions.audit`).
Each later stage adds its pages (`PAGES=Login,Account,...`).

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
