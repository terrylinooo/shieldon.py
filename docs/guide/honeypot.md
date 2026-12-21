# Honeypot

[All documentation](README.md)

Scanners pull API endpoints out of a site's scripts and try them. The
honeypot gives them some to find: decoy URLs that look like payment,
order and account endpoints, hidden in your built JavaScript, that no
person ever requests. This page covers what happens when one is
requested, the requests that are denied without a ban, how to set the
traps up, and how to keep them working.

![The honeypot: TrapGenerator writes decoy paths to shieldon-honeypot.json; your front-end build writes them into the built JavaScript; a scanner that requests a decoy reaches the middleware and is denied and banned, while a cross-site browser request is denied but not banned by default.](../images/honeypot.svg)

## What a trap does

A request to a trap, with any method, is denied and the address banned
for `ban_seconds` (a day; `None` for good, which also pushes it to the
[edge firewalls](edge-firewalls.md); a ban that expires stays in the
app). It gets the reason `honeypot`, and is [alerted](alerts.md) as
`honeypot_ban`. The stage only asks for the ban: give the `Firewall` a
`RequestedBans` to store it.

## Hits that do not ban

Some hits are denied without a ban, so nobody can turn the honeypot on
your own visitors:

- A browser's request that is not the site's own script fetching: only
  `Sec-Fetch-Site` `same-origin` (or `none`), `Sec-Fetch-Dest` `empty`,
  `Sec-Fetch-Mode` `cors` (or `same-origin`) and no `Sec-Purpose` are
  banned. An `<img>` on another site pointing at a trap, a link to one,
  and an `<a ping>` or `<link rel=prefetch>` in HTML your users post ban
  nobody. A request without any of these headers (scanners, scripts,
  command-line clients) is banned, unless it sends `Sec-Purpose` (a
  prefetch or prerender).

  The headers are the client's word: a scanner that sends
  `Sec-Fetch-Site: cross-site` with every request escapes the ban. Each
  of its requests to a trap is still denied, but its address is not
  banned for the rest of the site. To ban it anyway, pass
  `ban_cross_site=True`: a request that says `Sec-Fetch-Site: cross-site`
  or `same-site` then bans whatever its other headers say. The price is
  the attack the default prevents: any page your visitors open can then
  put a trap in an `<img>` and get them banned. A trap is hidden in your
  scripts, so a page must read your bundle to find one; see
  [Ban requests made for other sites](cross-site-bans.md).
- An internal address (loopback, private, CGNAT). Behind a proxy the
  `VisitorFactory` does not trust, every client looks like the proxy;
  banning it would ban everyone. Trust your proxies first; see
  [Installation](installation.md#behind-a-cdn-or-a-load-balancer).

## Setting it up

1. Make the trap file once and commit it with the app:

   ```python
   from shieldon.honeypot.trap_file import TrapFile
   from shieldon.honeypot.trap_generator import TrapGenerator

   traps = TrapFile("/srv/myapp/shieldon-honeypot.json")
   # 12 traps around the default keywords (payment, order, paypal, invoice, ...),
   # leaving out any path your app already serves.
   traps.write(TrapGenerator().generate(12, allowed=lambda path: not path.startswith("/api/")))
   # Or your own keywords:
   traps.write(TrapGenerator().generate(20, ["paypal", "invoice"]))
   ```

   This writes paths such as `/api/v2/payments/paypal/capture/8f3a1c` or
   `/billing/invoices/2210984/pdf`, with a name for each
   (`paymentsPaypalCapture`). `allowed` says whether a path may be used:
   refuse the paths your app serves, and the generator makes another.

2. Put the paths in your built JavaScript, where scanners look and no
   page calls them. The file is plain JSON; read it in your build and
   write a module your bundle imports, such as an endpoint map:

   ```python
   import json
   from pathlib import Path

   trap_set = traps.load()  # None when the file is missing or unusable
   endpoints = {trap.name: trap.path for trap in trap_set.traps}
   Path("/srv/myapp/assets/endpoints.js").write_text(
       "export const endpoints = " + json.dumps(endpoints, indent=2) + ";\n"
   )
   ```

   Import it from a script your pages load (and refer to it, so the
   bundler keeps it), as strings any scanner reading the script would
   take for endpoints. The code is never called: it requests nothing.

3. Put `HoneypotRule` in the pipeline below the IP rule and the stored
   rules, and give the `Firewall` a `RequestedBans`:

   ```python
   from shieldon.inspection.rules.honeypot_rule import HoneypotRule
   from shieldon.rules.requested_bans import RequestedBans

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

4. Deploy, with the trap file. The middleware sees every request, so a
   trap reaches the stage whatever your routes are; no route is needed.
   On [several servers](several-servers.md), the file ships with each
   deploy, like the code.

## Managing the traps

Keep one `TrapFile` for the process: it reads the file once and keeps
what it read for as long as the file stays the same, so each request
costs one `stat()`. `traps.problem()` says why a file cannot be used
(missing, unreadable, not a valid trap set); `traps.load()` never raises,
and without traps the stage lets everyone through.

To rotate the traps, write a new file, rebuild the front end and deploy
both together. The stage reads a new file on the next request. A request
matches a trap whatever its letter case and method, with the query
string and a trailing `/` dropped.

## Where it sits in the order

Keep `HoneypotRule` below the IP rule, the stored rules and the trusted
crawlers (the [order check](rule-components.md#the-order-check) warns
otherwise): an allowed address and a trusted crawler, which renders
scripts and may follow a URL it finds, skip it.

A client that claims a crawler's user agent (one of the `crawlers` you
pass) that the trusted crawlers stage could not verify (its lookup budget
spent, or DNS failing) is banned for 10 minutes at most; without that
stage above, nothing checks the claim, so leave `crawlers` empty and it
is banned like anyone. A visitor already under a temporary ban gets the
challenge page on a trap, as on any page: the ban comes after the
temporary ban. Allow your own monitors and security scanners before you
point them at the site.

## See also

- [Scanner probes](scanner-probes.md): the other stage that bans for a
  URL no visitor asks for.
- [Ban requests made for other sites](cross-site-bans.md).
