# Without a framework

[All documentation](README.md)

Shieldon needs only the standard library, so it runs in front of any
Python web application. You build the stages, the stores and the
`Firewall` yourself, then put the middleware in front of your app, or act
on the verdict in your own code. This page shows the setup, then adds the
honeypot, the scanner probes, ban alerts, the edge firewall sync and the
real client IP behind an edge.

- [The firewall](#the-firewall)
- [The middleware](#the-middleware)
- [Acting on the verdict yourself](#acting-on-the-verdict-yourself)
- [Notes](#notes)
- [Honeypot](#honeypot)
- [Scanner probes](#scanner-probes)
- [Alerts](#alerts)
- [Edge firewall](#edge-firewall)

## The firewall

The stores in SQLite, built once when the process starts:

```python
import sqlite3

from shieldon.actions.resolve_challenge import ResolveChallenge
from shieldon.captcha.image_captcha import ImageCaptcha
from shieldon.clock.system_clock import SystemClock
from shieldon.firewall import Firewall
from shieldon.inspection.filters.frequency_filter import FrequencyFilter
from shieldon.inspection.inspection_pipeline import InspectionPipeline
from shieldon.inspection.rules.ip_rule import IpRule
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.rules.user_agent_rule import UserAgentRule
from shieldon.rules.temporary_bans import TemporaryBans
from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_counter_store import SqlCounterStore
from shieldon.storage.sql.sql_rule_repository import SqlRuleRepository
from shieldon.storage.sql.sql_schema import SqlSchema

from myapp import config  # your own settings, outside the web root

db = Database(sqlite3.connect("/var/lib/myapp/shieldon.sqlite", check_same_thread=False))
# When installing, and again after an upgrade (it adds what is missing):
SqlSchema(db).create()

clock = SystemClock()
rules = SqlRuleRepository(db, clock)
counters = SqlCounterStore(db, clock)

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),  # e.g. ["127.0.0.1", "203.0.113.7"]
        RuleListRule(rules, clock),
        UserAgentRule(deny=["Ahrefs", "MJ12bot"]),
        FrequencyFilter(counters, clock, per_second=5, per_minute=60),
    ]
)

firewall = Firewall(pipeline, temporary_bans=TemporaryBans(rules, clock, seconds=3600))

# A random secret of at least 16 bytes. Or ProofOfWorkCaptcha or
# SliderCaptcha, with the same arguments; see CAPTCHA drivers.
captcha = ImageCaptcha(config.CAPTCHA_SECRET, counters, clock)
resolve = ResolveChallenge(rules, pipeline)
```

## The middleware

`Guard` turns a verdict into an answer; `WsgiMiddleware` and
`AsgiMiddleware` speak the protocols:

```python
from shieldon.http.visitor_factory import VisitorFactory
from shieldon.middleware import AsgiMiddleware, Guard, WsgiMiddleware

guard = Guard(firewall, captcha=captcha, resolve=resolve)
# List your load balancer or CDN here, or the client IP is REMOTE_ADDR.
visitors = VisitorFactory(trusted_proxies=[])

wsgi_app = WsgiMiddleware(wsgi_app, guard, visitors)  # PEP 3333
asgi_app = AsgiMiddleware(asgi_app, guard, visitors)  # ASGI 3
```

What the visitor gets:

- An allowed request goes on to your application, untouched.
- **deny**: a 403 block page. **queue**: a 503 page. Both carry
  `Retry-After` when the verdict says when to come back (for a visitor
  who just tripped a filter, the length of the temporary ban).
- **challenge**: a 403 page with the CAPTCHA, in a form that posts to
  `/shieldon/challenge` (`Guard.CHALLENGE_PATH`, or the `challenge_path`
  you give `Guard`), below the app's mount point (SCRIPT_NAME, or the
  ASGI `root_path`), with the page to go back to in the field `return`.
  The middleware answers that POST itself, without inspecting it, as the
  PHP package's challenge route does: an answer never counts as one more
  request from a banned visitor, and is never logged as a blocked visit.
  `ResolveChallenge` checks it. Solved: the temporary ban is lifted, the
  counts start over, and the visitor is redirected (303) to the page they
  asked for. Wrong: the form again, saying so (422). A visitor whose
  address is banned for good is sent back to the page, where the
  firewall shows the block page: a CAPTCHA never lifts a permanent ban.
- **challenge without a CAPTCHA** (no `captcha` given): the block page.
- A refused WebSocket handshake is closed before it is accepted (the
  server answers 403).

Every page goes out with `Cache-Control: no-store`. The body is read only
for the challenge form, and only as `application/x-www-form-urlencoded`
of at most 64 KiB (`Guard.MAX_FORM_BYTES`); the request body of any other
request is left to your application. The redirect after a solved CAPTCHA
stays on your site: anything that is not a plain path from the root
(a scheme, `//host`, a backslash, white space) becomes `/`.

The verdict is left for your application in `environ["shieldon.verdict"]`
(WSGI) or `scope["state"]["shieldon.verdict"]` (ASGI, `request.state` in
Starlette), `Guard.VERDICT` being the key. A request that already holds
one is not inspected again, so wrapping an app twice does not count its
requests twice.

Instead of a `Guard`, both adapters take a function that returns the one
in force, called once per request (in a worker thread for ASGI), to
apply settings changed at run time; see
[Settings and actions](settings-and-actions.md#applying-changes-without-a-restart).

`Guard` takes two more arguments:

- `form_options`: a function of the visitor and whether their last answer
  failed, returning the CAPTCHA's `FormOptions`: the language
  (`FormOptions("zh-TW")`), the texts by driver (`"image.label"`,
  `"pow.working"`, `"noscript"`, ...) and your Content-Security-Policy
  nonce, which the drivers put on their `<script>` and `<style>`.
- `pages`: an object with `blocked(verdict)` and
  `challenge(form, styles, options)`, each returning a whole HTML
  document, to draw the pages in your site's style. `styles` is the
  CAPTCHA's stylesheet (the slider has one) for a `<style>` in the
  `<head>`.

The ASGI middleware runs the inspection and the answer in a worker
thread (`asyncio.to_thread`), so the stores and the CAPTCHA are used from
several threads: open the SQLite connection with
`check_same_thread=False` (`Database` serializes the statements), or give
each store a thread-safe connection of its own. A request without a client
address (REMOTE_ADDR, or the ASGI scope's `client`) raises `ValueError`:
the firewall cannot work without one. That is what happens behind a proxy
that reaches the server over a Unix socket (nginx in front of
`gunicorn --bind unix:...` or `uvicorn --uds ...`): have the proxy send
the client's address (`proxy_set_header X-Forwarded-For
$proxy_add_x_forwarded_for;` in nginx) and trust the socket:
`VisitorFactory(trust_unix_socket=True)` reads the address from the
header when the peer has none. Do so only when nothing but your proxy can
reach the socket.

## Acting on the verdict yourself

The middleware is a thin layer; you can do what it does in a view or a
handler of your own. The same flow, written out:

```python
from shieldon.captcha.form_options import FormOptions
from shieldon.enums.action import Action
from shieldon.enums.challenge_outcome import ChallengeOutcome
from shieldon.http.visitor_factory import VisitorFactory

visitor = VisitorFactory().from_wsgi_environ(environ)
verdict = firewall.inspect(visitor)

if verdict.action is Action.CHALLENGE:
    # A 403 page with:
    # <form method="post" action="/your/challenge/route">
    #   <input type="hidden" name="return" value="{the page asked for}">
    #   {captcha.form(visitor, FormOptions("en"))}
    #   <button>Continue</button></form>
    ...
elif not verdict.is_allowed():
    retry_after = verdict.visible_context().get("retry_after")
    ...  # 403 (or 503 for Action.QUEUE), with Retry-After when retry_after is set
```

And on the route the form posts to, which you do not inspect (or each
answer counts as one more request):

```python
outcome = resolve(visitor, captcha, form)

if outcome is ChallengeOutcome.FAILED:
    ...  # the challenge page again, with FormOptions("en", retry=True) (422)
else:
    ...  # redirect (303) to form["return"], once checked to be a path on your site
```

Test a verdict with `verdict.is_allowed()`, not by comparing it with an
allow verdict: a request no stage decides is allowed with a verdict of
its own (`Verdict.undecided_allow()`).

## Notes

- The SQL stores work with any DB-API 2.0 connection: `sqlite3`, which
  the standard library ships, or MySQL, MariaDB and PostgreSQL through
  the driver you install (PyMySQL, MySQL Connector, psycopg, psycopg2).
  The tables are the PHP package's (`shieldon_` by default, the second
  argument of `Database`), so a PHP app and a Python app can share them.
- With a cache shared by every worker (your own object with `get`, `set`,
  `delete` and `has`), use `CacheCounterStore` for the counters instead.
- Pass an event dispatcher to `Firewall` and the actions to log blocked
  visitors or send alerts (see [Alerts](#alerts)).
  `shieldon.dispatch.event_dispatcher.EventDispatcher` is a minimal one.
  `SqlLogRepository` keeps the logs.
- Schedule `PruneExpired` (expired rules and old logs) and
  `SqlCounterStore.prune()` (expired counters) instead of running them
  on requests, on one server. See
  [Settings and actions](settings-and-actions.md).
- On several servers, share the database and the counter store.
- With the JavaScript cookie filter, print `cookie_filter.script(nonce)`
  in your pages' `<head>`.

## Honeypot

Make the trap file once with `TrapGenerator` and save it with `TrapFile`,
put `HoneypotRule` in the pipeline below the IP rule and the stored
rules, and give the `Firewall` a `RequestedBans` to store the bans the
stage asks for. Your router must send each trap's path to the firewall
(any method; the middleware sees every request), and your build must put
the paths in your scripts (`TrapFile.load().traps`, the traps whose
`path` is the URL; `load()` is None when the file is missing or
unusable):

```python
from shieldon.honeypot.trap_file import TrapFile
from shieldon.honeypot.trap_generator import TrapGenerator
from shieldon.inspection.rules.honeypot_rule import HoneypotRule
from shieldon.rules.requested_bans import RequestedBans

traps = TrapFile("/var/lib/myapp/shieldon-honeypot.json")
# Once: traps.write(TrapGenerator().generate(12))  # the default keywords

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),
        RuleListRule(rules, clock),
        # None bans for good. No crawler is spared: pass crawlers
        # (TrustedBot.defaults()) only with a TrustedBotRule above that denies impostors.
        HoneypotRule(traps, ban_seconds=86400),
        # ...
    ]
)

firewall = Firewall(
    pipeline,
    temporary_bans=TemporaryBans(rules, clock, seconds=3600),
    requested_bans=RequestedBans(rules, clock),
)
```

Any stage of yours can ask for a ban the same way: return
`Verdict.deny(reason, ban=BanRequest.for_seconds(3600))` (or
`BanRequest.for_good()`).
`BanRequest.for_seconds(3600).waiting_for(3, 600)` waits for the third
such request from the address within 600 seconds; `RequestedBans` counts
them in the counter store you give it, and bans at the first without one.

## Scanner probes

`DefaultCatalogue.groups()` is the shipped catalogue without the groups
switched off by default (`php_files`); pass the names to leave out
instead, or add your own groups. `ProbeRule` checks only the requests
that reach it, so run the firewall on every request (the middleware does).
Pass an `AppRoutes` (one method: the route that answers a visitor's path,
or None) to let your routes win over the patterns; `StaticAppRoutes`
takes a list of paths, written as patterns:

```python
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.probes.static_app_routes import StaticAppRoutes

probes = ProbeCatalogue(
    # The groups in the order they are tried, your own patterns first.
    {"custom": ["/old-admin/"], **DefaultCatalogue.groups([DefaultCatalogue.PHP_FILES, "devices"])},
    exceptions=["/blog/wp-content/"],
)

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),
        RuleListRule(rules, clock),
        # A ban of a day at the third probe within 10 minutes; ban_cross_site=True
        # also bans what a browser requested for another site.
        ProbeRule(
            probes,
            ban_seconds=86400,
            ban_after=3,
            ban_window=600,
            routes=StaticAppRoutes(["/info.php", "/admin/"]),
        ),
        # ...
    ]
)

firewall = Firewall(
    pipeline,
    # The counter store counts the probes before the ban, an IPv6 client by its /64.
    requested_bans=RequestedBans(rules, clock, counters, ipv6_prefix=64),
)
```

## Alerts

Ban alerts go to a Slack or Discord webhook and to a Telegram chat
through the standard library's HTTP client. Wire them into the firewall's
events:

```python
import os

from shieldon.actions.ban_ip import BanIp
from shieldon.alerts.alert_channels import AlertChannels
from shieldon.alerts.alert_composer import AlertComposer
from shieldon.alerts.alert_throttle import AlertThrottle
from shieldon.alerts.send_ban_alerts import SendBanAlerts
from shieldon.alerts.urllib_webhook_poster import UrllibWebhookPoster
from shieldon.dispatch.event_dispatcher import EventDispatcher
from shieldon.enums.alert_kind import AlertKind
from shieldon.events.visitor_blocked import VisitorBlocked
from shieldon.http_client.urllib_client import UrllibClient

# A short timeout: the request that caused the ban waits for the channels.
poster = UrllibWebhookPoster(UrllibClient(timeout=3))

# Only the channels you configured: an empty or missing setting leaves its
# channel out. A malformed one costs its own channel, reported, not the request.
channels = AlertChannels.from_settings(
    poster,
    {
        "slack_webhook_url": os.environ.get("SHIELDON_SLACK_WEBHOOK_URL"),
        "discord_webhook_url": os.environ.get("SHIELDON_DISCORD_WEBHOOK_URL"),
        "telegram_bot_token": os.environ.get("SHIELDON_TELEGRAM_BOT_TOKEN"),
        "telegram_chat_id": os.environ.get("SHIELDON_TELEGRAM_CHAT_ID"),
    },
)

alerts = SendBanAlerts.throttled(
    channels,
    # One alert per kind every 10 minutes, then "N more bans during this period".
    AlertThrottle(counters, clock, window=600),
    AlertComposer(site="example.com", timezone="Asia/Taipei"),
    kinds=[AlertKind.BAN_ESCALATED, AlertKind.TEMPORARY_BAN, AlertKind.MANUAL_BAN],
)


def log_blocked(event: VisitorBlocked) -> None:
    print("Shieldon blocked", event.visitor.ip)


events = EventDispatcher(alerts.listeners(), {VisitorBlocked: [log_blocked]})

firewall = Firewall(pipeline, events, TemporaryBans(rules, clock, seconds=3600))
ban = BanIp(rules, clock, events)  # manual bans alert too
```

- Keep the webhook URLs and the bot token in your configuration or the
  environment: they are secrets. They never appear in what the senders
  raise or report, nor in `repr()` of them, and pickling refuses them:
  the senders keep them in a `shieldon.alerts.secret.Secret`.
- A sender's constructor raises `InvalidAlertSetting` (a `ValueError`
  whose `key` names the setting) when its URL, token or chat id is
  malformed. `AlertChannels.from_settings()` catches that: the channel is
  left out, the error goes to its `report` callable (the
  `shieldon.alerts` logger by default), and the other channels and the request carry on.
- `AlertComposer`, `AlertThrottle` and `SendBanAlerts` raise
  `InvalidAlertSetting` for a value out of bounds, on purpose, so a typo
  is never quietly replaced: build them once, at start-up.
- `kinds` defaults to permanent bans only (`BAN_ESCALATED`). It takes
  `AlertKind` members or their values (`"ban_escalated"`,
  `"temporary_ban"`, `"manual_ban"`, `"honeypot_ban"`, `"probe_ban"`,
  `"stage_ban"`).
- With the throttle, a ban sends at most two messages per channel, so the
  request that caused it waits at worst about 2 x channels x the client's
  timeout. Keep the timeout short, or send the alerts after the response
  (below). A window's summary goes out with the first alert of a later
  window; to send it even when no ban follows, call `alerts.flush()` from
  a scheduled job at least once per window, with `alerts` built the same
  way (the same store, `window`, `scope` and `kinds`).
- Nothing is retried, and a channel that fails does not stop the others.
  Failures go to the `report` callable, `(exception, channel) -> None`;
  log `AlertLog.describe(exception)`, which never quotes a URL or a token,
  rather than the exception itself.
- To check the channels, send a test message:
  `channels.send(AlertComposer().test(datetime.now(UTC)))` returns each
  channel's failure, or None when it was delivered.

### Sending alerts after the response

To keep the visitor from waiting for the channels at all, hold the ban
events with `DeferredAlerts` and send their alerts once the response is
out:

```python
from shieldon.alerts.deferred_alerts import DeferredAlerts

deferred = DeferredAlerts(alerts)
events = EventDispatcher(deferred.listeners(), {VisitorBlocked: [log_blocked]})

# After each response, off the request path: a background task in an ASGI
# framework, a thread or your task queue in a WSGI one.
deferred.send()
```

## Edge firewall

Permanent bans can be pushed to a Cloudflare IP list, AWS WAF IP sets,
Google Cloud Armor address groups or Azure WAF custom rules, so those
clients are dropped at the edge before they reach your server. `EdgeSync`
reconciles: each run reads the list, compares it with the active permanent
bans and applies the difference, so lifted and expired bans leave the
list, and a failed run or a hand edit is put right by the next one. Give
Shieldon a list of its own, blocked by one WAF rule. No cloud SDK is
needed. Run it from cron, for example every five minutes, with the same
`config` and `rules` as your application:

```python
import os
import sys

from shieldon.edge.desired_blocklist import DesiredBlocklist
from shieldon.edge.edge_providers import EdgeProviders
from shieldon.edge.edge_safety import EdgeSafety
from shieldon.edge.edge_sync import EdgeSync
from shieldon.edge.urllib_edge_http import UrllibEdgeHttp
from shieldon.http_client.urllib_client import UrllibClient

http = UrllibEdgeHttp(UrllibClient(timeout=10))

sync = EdgeSync(
    DesiredBlocklist(
        rules,
        # Never pushed: your own servers and load balancers, and the list IpRule allows.
        EdgeSafety(never_block=["198.51.100.10", "2001:db8::10"], allowed=config.IP_ALLOW),
        max_entries=5000,  # the most recent bans first; keep it within your plan's list limit
    ),
    EdgeProviders.from_settings(
        http,
        {
            "cloudflare_api_token": os.environ.get("SHIELDON_CLOUDFLARE_API_TOKEN"),
            "cloudflare_account_id": os.environ.get("SHIELDON_CLOUDFLARE_ACCOUNT_ID"),
            "cloudflare_list_id": os.environ.get("SHIELDON_CLOUDFLARE_LIST_ID"),
        },
    ),
)

# python shieldon_edge.py --dry-run shows the difference and changes nothing.
for result in sync.run(dry_run="--dry-run" in sys.argv).values():
    print(result.summary())
```

- The other providers' settings are `aws_*`, `google_*` and `azure_*`,
  read the same way (`EdgeProviders.from_settings()` lists them).
- Only permanent bans are pushed: manual bans, escalated bans and bans a
  stage asked for without an expiry. Temporary bans stay with the
  firewall, whose CAPTCHA lifts them. Private, loopback, documentation
  and other special-purpose addresses are never pushed, nor anything in
  `never_block` or `allowed`; pass `is_trusted_bot=` to keep trusted
  crawlers off the list too.
- `run()` never raises for a provider: each result says what changed and,
  on failure, why, with the credentials redacted. Nothing here runs on
  the request path, so an outage at the edge never slows your site.
- Run one sync at a time per list. `SyncEdge` does the same and keeps
  each run in an `EdgeStateRepository` (`SqlEdgeStateRepository`), for
  a health check.

### The real client IP behind an edge

Behind an edge, build the visitors with
`VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE, proxies=[...])` (or
`AWS`, `GOOGLE`, `AZURE`) instead of listing trusted proxies, and pass it
to the middleware. It reads the edge's header only when the connection
comes from the edge's published ranges or the proxies you list. The
ranges ship with Shieldon; to use fresher ones, pass
`EdgeRanges.load(edge, directory)` as its `ranges`, read from files that
`EdgeRanges.write()` refreshes.

## See also

- [How it works](how-it-works.md): the stages and verdicts.
- [Framework recipes](frameworks.md).
- [CAPTCHA drivers](captcha.md).
- [Settings and actions](settings-and-actions.md).
