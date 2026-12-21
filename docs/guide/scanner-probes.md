# Scanner probes

[All documentation](README.md)

Vulnerability scanners try the same paths on every site: `/.env`,
`/.git/config`, `/wp-login.php`, `/phpmyadmin/`, `/backup.sql`,
`/vendor/phpunit/.../eval-stdin.php`, a web shell's name. The `ProbeRule`
stage denies those requests and bans a client that keeps trying. This
page covers the ban, the catalogue of paths, how to choose groups and
write patterns, and why your own routes always win.

## What it does

`ProbeRule` denies a request for a probe path, with any method, with the
reason `scan_probe`, and bans the client once it has made `ban_after`
such requests within `ban_window` seconds (3 within 10 minutes by
default) for `ban_seconds` (a day; `None` for good, which also pushes it
to the [edge firewalls](edge-firewalls.md)). Each probe is denied either
way: the count only spares a person who followed one stale link, where a
scanner tries dozens.

- The count is kept in the counter store you give `RequestedBans`, so it
  is shared by your servers when the store is. Without a counter store,
  `RequestedBans` bans at the first probe.
- It adds up the current window and the one before, so a scanner pacing
  its probes to the window's edge is still counted.
- It counts an IPv6 client by its network (`ipv6_prefix`, /64 by
  default), as the frequency filter does; each address the count catches
  is banned.
- The ban is [alerted](alerts.md) as `probe_ban`; leave it out of the
  alerts' `kinds` on a public site, as probes are the background noise of
  any public site.

The middleware sees every request, so every probe reaches the stage,
whatever your routes are.

![How a scanner probe meets the firewall: the middleware sees every request before your router; the scanner probes stage compares the path with the catalogue, lets a path your app serves (AppRoutes) through, and denies the others with a 403 logged as scan_probe, banning the address for a day at the third probe within 10 minutes.](../images/probes.svg)

## The catalogue

The paths come in groups, kept in
`shieldon.probes.default_catalogue.DefaultCatalogue` and updated with the
package:

| Group | Examples |
|---|---|
| `dotfiles` | `.env`, `.env.*`, `.git/`, `.svn/`, `.aws/`, `.ssh/`, `.htpasswd`, `.DS_Store`, `.idea/`, at any depth |
| `wordpress` | `wp-login.php`, `xmlrpc.php`, `wp-config*`, `wp-admin/`, `wp-includes/`, `wp-content/plugins/` (not `wp-content/uploads`) |
| `db_admin` | `phpmyadmin*/`, `adminer*.php` at any depth; `/pma/`, `/adminer/` from the root |
| `server_info` | `phpinfo.php`, `info.php`, `server-status` |
| `cms` | Drupal, Joomla, Magento, TYPO3 and other CMS paths |
| `frameworks` | `_ignition/`, `telescope/`, `horizon/`, `_debugbar/`, `vendor/phpunit/`; `/actuator/` from the root |
| `config_files` | `config.json`, `config.php.bak`, `web.config`, `docker-compose.yml`, `appsettings.json` |
| `backups` | `*.sql` and its archives, `backup.zip`, `site.tar.gz` and other editor copies; `/backup/`, `/backups/` from the root |
| `webshells` | `shell*.php`, `c99.php`, `wso*.php`, `alfa*.php` |
| `devices` | router, VPN gateway, Exchange, Tomcat, WebLogic and Solr paths |
| `php_files` | any `.php`, `.asp`, `.aspx` or `.jsp` URL; off by default |

A pattern that is an ordinary word (`backups`, `adminer`, `actuator`)
matches from the root only, so `/settings/backups` stays yours. A Python
site serves no `.php` file, so switching `php_files` on is usually safe
there, and catches every PHP probe the other groups do not name.

## Choosing groups and patterns

`DefaultCatalogue.groups()` returns the shipped groups without those
switched off by default (`DefaultCatalogue.OFF`, which is `php_files`);
pass the names to leave out instead. `ProbeCatalogue` takes the groups
in the order they are tried, and the exceptions: paths that are never
probes, such as those your web server serves without the app, or used to
serve (a site that moved off WordPress keeps old links to
`/wp-content/...`).

```python
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.rules.requested_bans import RequestedBans

probes = ProbeCatalogue(
    {
        "custom": ["/old-admin/"],  # your own patterns, tried first
        **DefaultCatalogue.groups(off=["devices"]),  # every group but devices, php_files on
    },
    exceptions=["/blog/wp-content/"],
)

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),
        RuleListRule(rules, clock),
        # A ban of a day at the third probe within 10 minutes.
        ProbeRule(probes, ban_seconds=86400, ban_after=3, ban_window=600),
        # ...
    ]
)

firewall = Firewall(
    pipeline,
    # The counter store counts the probes before the ban, an IPv6 client by its /64.
    requested_bans=RequestedBans(rules, clock, counters, ipv6_prefix=64),
)

print(probes.find("/api/.env"))  # which group and pattern take a path, or None
```

Build the catalogue once, at start-up: it compiles its patterns then.
`probes.find(path)` says which pattern takes a path, the tester the PHP
panel offers. It takes the path as the stage sees it, decoded and resolved
(`/.env`, not `/%2eenv`); for a raw request path, pass the visitor's
`visitor.normalized_path`. The run-time settings `probes.disabled_groups`,
`probes.enabled_groups`, `probes.patterns`, `probes.exceptions` and the
ban's keys hold the same choices, should you let an administrator change
them; see [Configuration](configuration.md#run-time-settings).

## Writing a pattern

A pattern is written the way the catalogue's are, with no regular
expression:

| Pattern | Matches |
|---|---|
| `/wp-login.php` | That path, from the root. |
| `/wp-admin/` | A trailing `/`: the path and everything below it. |
| `/*.sql` | `*` stands for any characters within one segment. |
| `**/.env` | A first segment `**` matches at any depth: `/.env`, `/api/.env` and `/django/core/.env` alike. |

Letter case is ignored. A pattern needs at least 3 characters besides
`*` and `/`, and at most 8 stars, so none can take every path; one that
does not fit raises `InvalidProbePattern`. A pattern cannot end a segment
with a dot, which no path compared keeps.

Paths are compared decoded and resolved, a `\` read as `/`, each segment
cut at a NUL byte and without trailing dots and spaces, so `/%2eenv`,
`//.env`, `/x/../.env`, `/.ENV` and `/.env.` are all `/.env`.

## A route of your app always wins

A path your app serves is never a probe, whatever the patterns say: an
app that serves `/info.php` keeps it. Give `ProbeRule` your routes as an
`AppRoutes`, an object with one method, `answering(visitor)`, returning
the route that serves the visitor's path or `None`.
`StaticAppRoutes` takes a list of paths, written as patterns:

```python
from shieldon.probes.static_app_routes import StaticAppRoutes

stage = ProbeRule(probes, routes=StaticAppRoutes(["/info.php", "/admin/", "**/status.json"]))
```

Or ask your framework's router. An `AppRoutes` must not raise, and must
not count a route that answers anything (a catch-all such as
`/<path:anything>`, a fallback): those would make every path yours.

```python
from shieldon.inspection.visitor import Visitor
from werkzeug.exceptions import HTTPException

from myproject.app import app  # a Flask app


class FlaskRoutes:
    """The Flask route that serves a visitor's path, catch-alls left out."""

    def answering(self, visitor: Visitor) -> str | None:
        adapter = app.url_map.bind("localhost")
        try:
            endpoint, _ = adapter.match(visitor.normalized_path, method=visitor.method)
        except HTTPException:
            return None
        return None if endpoint == "catch_all" else endpoint


stage = ProbeRule(probes, routes=FlaskRoutes())
```

The stage asks only for a path a pattern takes, so the router is not
consulted on ordinary requests. Without `routes`, only the exceptions say
which paths are yours.

### Single-page apps and catch-all routes

A single-page app, or a catch-all route, sends every path to one
handler, so no probe path is ever "yours", and the stage denies each one
before the handler runs. If your front end routes a path that a pattern
lists (a `/backups` page, an `/adminer` screen), add it to the
exceptions, or switch its group off; `probes.find()` tells you which
pattern takes a path.

## Hits that do not ban

The rest works as for the [honeypot](honeypot.md#hits-that-do-not-ban):

- An internal address is denied but never banned.
- A manual ban stays as it is.
- A client that claims a trusted crawler's user agent (one of the
  `crawlers` you pass) without being verified is banned for 10 minutes at
  most.
- A browser's request made for another site (an `<img>` on someone's page
  pointing at `/.env`) is denied but not banned unless you pass
  `ban_cross_site=True`; see
  [Ban requests made for other sites](cross-site-bans.md) for what the
  switch catches and what it does not.

Keep the stage below the IP rule, the stored rules and the trusted
crawlers; allow your own security scanners before you point them at the
site. A page cached in front of the app (a CDN, a static file the web
server serves) never reaches Python; neither does a probe the web server
answers itself, such as `/.git/config` under a rule that denies dotfiles.

## See also

- [Honeypot](honeypot.md).
- [Ban requests made for other sites](cross-site-bans.md).
- [Rule components](rule-components.md#try-a-request): trying a path
  against the pipeline.
