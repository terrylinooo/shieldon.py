# Running on several servers

[All documentation](README.md)

Shieldon runs the same on one server and on several app servers, VMs or
containers behind a load balancer, and in each of them on as many worker
processes and threads as your server runs, provided they share the state
below. This page lists what state lives where, what must be shared, what
breaks when it is not, and how to run the scheduled jobs and trusted
proxies across servers.

## In short

Behind a load balancer, every server (and every worker process on one
server) must share one database for the rules, logs and settings, one
counter store, and the same CAPTCHA secret. Otherwise each counts on its
own and a client spreading its requests over them slips under the limits.
Run the scheduled jobs (the clean-up, the edge sync) on one server.

## What state lives where

| State | Where | Shared by |
|---|---|---|
| Rules (bans, allows, temporary bans and their escalation attempts) | the database, `shieldon_rules` (`SqlRuleRepository`) | the database |
| Logs, if you write them | the database, `shieldon_logs` (`SqlLogRepository`) | the database |
| Run-time settings, the pipeline order and switches | the database, `shieldon_settings` (`SqlSettingsRepository`) | the database; each process reads them when it builds its stages |
| Edge sync state (last run, entries held) | the database, `shieldon_edge_syncs`, `shieldon_edge_entries` | the database |
| Filter counters (frequency, cookie, referer, multi-session), the probes counted before a ban, session-limit pools, used CAPTCHA tokens, the slider's miss limit, trusted crawlers' lookup budgets and remembered outcomes, alert throttle | the counter store (`SqlCounterStore` or `CacheCounterStore`) | the counter store |
| DNS answers for the rDNS rule | the cache you give `CachedResolver` | nothing needed: a per-server cache only looks up again |
| Session id (the multi-session and session-limit filters count by it) | the visitor's session cookie, read by your `session_id` function | your framework's session signing key, the same on every server |
| CAPTCHA tokens | the visitor's form, signed with the driver's `secret` | the same secret on every server |
| Slider backgrounds' scaled copies | `cache_directory`, on each server's own disk | nothing needed: each server decodes a picture once |
| Honeypot trap file | the file you give `TrapFile`, committed with the app | the deploy: every server gets the same file |
| Edge ranges, if refreshed | the directory you give `EdgeRanges.load()` | refresh them on every server, or keep the directory on storage they share |

The image, proof-of-work and slider CAPTCHAs keep nothing in a session:
their tokens are signed for the visitor's IP and marked as used in the
counter store, so a token issued by one server is accepted by another
only when every server has the same `secret` and the same counter store.
reCAPTCHA and Turnstile are verified with the provider.

Drawing a CAPTCHA costs CPU on every challenge page: the image CAPTCHA
and the slider draw their PNGs in pure Python, a few milliseconds each;
proof of work costs nothing on the server, its cost is in the browser.

## What must be shared

- **One database** for every server. Run `SqlSchema(db).create()` once
  per deploy.
- **One counter store**: `SqlCounterStore` on the same database (atomic),
  or `CacheCounterStore` on a cache every server reaches, such as Redis
  (read-then-write, so racing requests can lose a count). An in-process
  store (`InMemoryCounterStore`) counts in one worker process only: with
  four workers, a client gets four times the limits.
- **The same CAPTCHA secret** on every server, and the same session
  signing key for the session filters. The session filters count by the
  session id in the visitor's cookie, never by what the session holds, so
  they need the shared counter store and one signing key, not a shared
  session backend or sticky sessions.

## What breaks when it is not

- **A counter store per process or per server.** Each counts on its own.
  An attacker who spreads requests over N workers sends N times the limit
  before a filter trips; a CAPTCHA token already used on one is accepted
  again on another, and each spends its own trusted crawler lookup
  budget.
- **Settings read once at start-up.** A change stored with
  `UpdateSettings` reaches the process that made it at once (through
  `SettingsUpdated`), and the others when they next build their stages;
  see [Applying changes without a restart](configuration.md#applying-changes-without-a-restart).
- **Two edge syncs at once.** The sync converges anyway, but some
  providers refuse concurrent changes (Cloudflare allows one bulk
  operation at a time; AWS WAF and Azure check a lock token). Run it on
  one server, or hold a lock of your own around it.
- **A different CAPTCHA secret on each server.** A token signed on one
  server is refused on another, and the visitor sees "the check failed".

## Scheduling

Run the scheduled jobs from cron, a systemd timer or your task queue's
scheduler, on one server:

| Job | How often |
|---|---|
| `PruneExpired(...)(log_days=30)` and `counters.prune()` | Daily. See [The clean-up](actions.md#the-clean-up). |
| The edge sync (`EdgeSync.run()` or `SyncEdge`) | Every few minutes. See [Edge firewalls](edge-firewalls.md#setting-it-up). |
| `alerts.flush()`, with a throttle | At least once per throttle window. See [Alerts](alerts.md#how-alerts-are-sent). |
| Refreshing the edge ranges (`EdgeRanges.write()`) | Weekly, on every server or into shared storage. |

## Trusted proxies behind a load balancer and an edge

The client's address must survive every hop:

- **A load balancer only.** List its addresses or subnet in
  `VisitorFactory(trusted_proxies=[...])`.
- **An edge (Cloudflare, CloudFront, Google, Azure Front Door) in front
  of a load balancer.** Use `VisitorFactory.for_edge(edge, proxies=[...])`
  with the load balancer's subnet in `proxies`: Shieldon then trusts the
  edge's ranges and your load balancer, and walks `X-Forwarded-For` from
  the right past both. See
  [Edge firewalls](edge-firewalls.md#the-real-client-ip-behind-an-edge).
- Configure your framework's proxy handling for the rest of the app too,
  and make the servers reachable only through the load balancer, or a
  client can connect directly and name any address it likes in the
  headers.
- List the servers', the load balancer's and the NAT gateway's addresses
  in the IP allow list and in the edge sync's `never_block`, so they are
  never banned or pushed to the edge.

## See also

- [Installation](installation.md).
- [Storage](storage.md).
