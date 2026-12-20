# How it works

[All documentation](README.md)

This page explains what Shieldon does with a request: the terms it uses,
the inspection pipeline every request goes through, the verdicts it can
reach, the rules and filters that reach them, and the bans that follow.

## Terms

| Term | Meaning |
|---|---|
| Stage | One step of the inspection pipeline: a rule or a filter. |
| Rule | A stage that decides from what the request looks like (its address, user agent, headers, path). |
| Filter | A stage that decides from how the client behaves over time (its counts). |
| Verdict | What a stage decides: allow, deny, challenge or queue. |
| Blocked | A request that got any verdict but allow. |
| Trusted crawler | A search engine crawler (Google, Bing and others) verified by DNS. |
| Temporary ban | A ban that starts when a stage (usually a filter) challenges a visitor; it ends after a while, or when the visitor solves the CAPTCHA. |
| Permanent ban | A ban that never ends on its own and that a CAPTCHA cannot lift: an escalated ban, a manual ban without an expiry, or a stage-requested ban without one. These can be pushed to the edge firewalls. |
| Manual ban | A ban your code makes with `BanIp`, with or without an expiry. A CAPTCHA cannot lift it. |
| Stage-requested ban | A ban a stage asks for when it denies, such as the honeypot's: for a day by default, or without an expiry. |

## Layers

From the outside in, a request meets:

- **Edge.** Cloudflare, AWS WAF, Google Cloud Armor or Azure WAF, in front
  of the server. Permanent bans can be pushed there, so a banned client is
  dropped before it costs the server anything. Behind an edge, Shieldon
  reads the client's real address from the edge's header
  (`VisitorFactory.for_edge()`). See
  [Without a framework](without-a-framework.md#edge-firewall).
- **Application.** The middleware runs in front of your code. Its rules
  decide from what a request looks like, its filters from how the client
  behaves; a suspicious client gets a CAPTCHA and a temporary ban, and
  one that keeps going can be banned for good.

## The inspection pipeline

Each request becomes a `Visitor` (IP, user agent, headers, session,
method, path), built by `VisitorFactory` from the WSGI environ or the
ASGI scope. The `Firewall` runs it through the `InspectionPipeline`: the
stages you list, in order. The first stage that returns a verdict
decides; a visitor that passes every stage is allowed.

The order the PHP package's configuration uses, a good default:

| Stage | What it decides from |
|---|---|
| `IpRule` | The IP allow and deny lists. |
| `RuleListRule` | The allows and bans stored in the database. |
| `TrustedBotRule` | Trusted crawlers: search engines, verified by DNS. |
| `HoneypotRule` | A request for a decoy URL. |
| `ProbeRule` | A path vulnerability scanners try. |
| `UserAgentRule` | The user agent. |
| `HeaderRule` | The request's headers. |
| `RdnsRule` | The client's reverse DNS name. |
| `FrequencyFilter` | How many requests the client sent. |
| `CookieFilter` | Whether the client ran the JavaScript cookie script. |
| `RefererFilter` | Requests without a `Referer`. |
| `MultiSessionFilter` | Sessions per client. |
| `SessionLimitFilter` | Visitors online at once. |

Keep the rules before the filters: an allowed IP or a trusted crawler
skips every stage after its rule. `OrderJudge` checks an order and warns
about the mistakes it finds (an allow list below a filter, the session
limit with no frequency filter in front). A request no stage decides gets
`Verdict.undecided_allow()`, an allow: test a verdict with
`verdict.is_allowed()`.

## Verdicts

| Verdict | What the visitor gets from the middleware |
|---|---|
| allow | Your application. |
| deny | A 403 page. |
| challenge | A 403 page with a [CAPTCHA](captcha.md). Solving it lifts the visitor's temporary ban, starts their counts over and sends them back to the page they asked for. |
| queue | A 503 page saying the site is busy (the online limit). |

`Retry-After` is sent with the 403 pages too when the block ends, on
purpose: a temporary ban ends, and it is the header clients already read
for "come back later". For a visitor who just tripped a filter it is the
length of the temporary ban, not the filter window. Internal reason codes
(such as `minutely_limit`) are never shown on the default pages: they
would tell a scraper which limit it hit.

## Rules

- `IpRule`: IPv4 and IPv6 addresses and CIDR ranges. The allow list
  wins; `deny_all=True` denies everyone not allowed.
- `RuleListRule`: the allows and bans stored in the database (manual
  allows and bans, temporary bans, the bans stages asked for). Give it an
  `Escalation` to turn temporary bans into permanent ones (below).
- `TrustedBotRule`: Google, Bing, Yahoo, Yandex, Facebook and Twitter, and
  any crawler you add, verified by reverse and forward DNS. A trusted
  crawler is allowed; impostors using their user agent are denied. Each
  outcome is remembered per address, and new addresses are verified
  within a lookup budget, so a flood of fake crawlers cannot hold every
  worker in DNS lookups.
- `HoneypotRule`: bans a client that requests a decoy URL.
- `ProbeRule`: denies the paths vulnerability scanners try, such as
  `/.env` or `/wp-login.php`, and bans a client that keeps trying.
- `UserAgentRule`: fragments of user agents to deny, and optionally an
  empty user agent.
- `HeaderRule`: header values to deny, and headers every browser sends
  that a request must have.
- `RdnsRule`: denies hostnames under the domains you list, and optionally
  clients without a hostname or whose hostname does not resolve back. It
  looks up DNS on every request (cached per address) with no lookup
  budget, so use it only behind something that bounds that.

## Filters

Filters count what each client does, and challenge a client over a limit:

- `FrequencyFilter`: requests per second, minute, hour and day (`None`
  turns one limit off).
- `CookieFilter`: a cookie set by JavaScript (`cookie_filter.script()`
  in your pages).
- `RefererFilter`: requests without a `Referer`.
- `MultiSessionFilter`: distinct sessions per client; give the middleware
  a `session_id` function.
- `SessionLimitFilter`: visitors online at once. Instead of a challenge,
  a visitor over the limit is queued (a 503). Visitors are counted by
  session, so keep the frequency filter in front.

A client is an IPv4 address or an IPv6 network (a `/64` by default,
`ipv6_prefix`). The counts are kept in the counter store, which every
worker must share: `SqlCounterStore`, or `CacheCounterStore` over a cache
of your own.

## Bans

- **Temporary bans.** Give the `Firewall` a `TemporaryBans` and a visitor
  a stage challenges is banned for its `seconds` (an hour) and sees the
  CAPTCHA on every request until they solve it or the ban ends. Without
  it, the challenge lasts only as long as the window that tripped.
- **Escalation** (off unless you give `RuleListRule` an `Escalation`). A
  banned visitor that keeps sending requests in quick succession is
  banned for good: `attempts` (10) requests, each at most `within` (5)
  seconds after the last; a pause longer than `reset_after` (1,800)
  seconds starts the count over. Use it with care: people trip it too
  (someone reloading the challenge page, many users behind one address).
  The answers to the CAPTCHA do not count: the middleware takes the
  challenge form without inspecting it.
- **Manual bans** are made with `BanIp` and lifted with `UnbanIp`; see
  [Settings and actions](settings-and-actions.md). A CAPTCHA cannot lift
  them.
- **Bans a stage asks for.** The honeypot and the scanner probes ban the
  client themselves, for a day by default, through the `RequestedBans`
  you give the `Firewall`.

Bans are read by `RuleListRule`. Without it in the pipeline, temporary
bans are still stored but nothing acts on them, so leave `TemporaryBans`
out as well.

## See also

- [Without a framework](without-a-framework.md): the whole setup.
- [Framework recipes](frameworks.md).
