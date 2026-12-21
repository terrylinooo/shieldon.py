# Known limitations

[All documentation](README.md)

What Shieldon for Python does not do, or does with a trade-off you
should know about before you rely on it.

- **Bans are per address, counts per network.** Temporary bans and
  escalation are per IP address, while the filters count IPv6 clients
  per `/64` (`ipv6_prefix`). A client rotating addresses inside its `/64`
  trips the filters again at once, since the count is shared, but each
  new address gets its own ban. Keying bans on the network would also ban
  everyone sharing it, and a permanent ban on a `/64` is too blunt to be
  a default.
- **The firewall fails closed.** If the database is down, requests
  through the middleware fail instead of going through unchecked (see
  [Installation](installation.md#create-the-tables)).
- **The core is synchronous.** The stores and DNS lookups block. The
  ASGI middleware runs the firewall in a worker thread
  (`asyncio.to_thread`), so the event loop never waits, but each request
  holds a thread from the default executor while it is inspected.
- **DNS lookups block a worker.** The trusted crawler and rDNS rules
  block a thread until the resolver answers. The trusted crawlers ration
  their lookups; keep the resolver's timeout short (for example
  `options timeout:1 attempts:1` in `/etc/resolv.conf`, or a local
  caching resolver), and give `RdnsRule` a `CachedResolver`.
- **The MySQL upsert uses `VALUES(column)`**, deprecated since MySQL
  8.0.20 but still supported, so MariaDB and MySQL 5.7 keep working.
- **No admin panel, REST API or MCP server.** Those are the PHP
  package's Laravel integration. The Python port ships the actions,
  queries and checks they stand on (`BanIp`, `UpdateSettings`,
  `ArrangePipeline`, `OrderJudge`, `PipelineTrial`, `Dashboard`), for an
  admin page of your own.
- **No rate limit on the challenge form.** The middleware cannot add a
  throttle in front of `/shieldon/challenge` as the PHP package's route
  does; put one in your proxy (see [CAPTCHA drivers](captcha.md#the-challenge-form)).
- **Components** cannot read the query string or the body (a `Visitor`
  holds neither).
- **Shieldon never changes the server's own firewall.** Your web
  application must not run as root, so nftables and iptables are left
  alone by design. To drop banned clients before Python runs, use the
  [edge firewalls](edge-firewalls.md), or [fail2ban](fail2ban.md) on a
  single server reached directly.

## See also

- [PORTING.md](../../PORTING.md): every deliberate difference from the
  PHP package.
- [CHANGELOG.md](../../CHANGELOG.md).
