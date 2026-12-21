# Edge firewalls

[All documentation](README.md)

Shieldon decides who is banned; an edge firewall (Cloudflare, AWS WAF,
Google Cloud Armor, Azure WAF) can drop those clients before they reach
the server. This page covers what is pushed and what never is, setting
up the sync, each provider's setup and limits, and reading the client's
real address behind an edge.

- [What is pushed](#what-is-pushed)
- [What is never pushed](#what-is-never-pushed)
- [How the sync works](#how-the-sync-works)
- [Setting it up](#setting-it-up)
- [Providers](#providers)
- [The real client IP behind an edge](#the-real-client-ip-behind-an-edge)

## What is pushed

- **Permanent bans and manual bans**: every manual ban (with or without
  an expiry), temporary bans escalated to permanent ones, and bans for
  good a stage asked for (the [honeypot](honeypot.md)'s, the
  [scanner probes](scanner-probes.md)', with `ban_seconds=None`). A ban a
  stage asked for with an expiry is not pushed: it would churn the edge
  list and could push the manual bans past the cap.
- **Temporary bans stay in the application.** The firewall challenges
  those visitors, and solving the CAPTCHA lifts the ban, which a client
  dropped at the edge could never do.
- **Manual bans first, then the most recent, up to a cap** (`max_entries`,
  1,000 by default), so automatic bans never take a manual ban's place.
  Older bans past the cap stay with the firewall, which still refuses
  them. Keep the cap within the provider's limit (see each
  [provider](#providers)).

`DesiredBlocklist.pushes(rule)` is the test: it says whether a stored
rule is one the sync pushes.

## What is never pushed

An entry is never pushed when it shares any address with:

- a special-purpose range: private, loopback, link-local, CGNAT,
  documentation, benchmarking, multicast and reserved space;
- `never_block`: addresses and ranges you list, such as the server's own
  addresses, its load balancers and the office;
- `allowed`: the IP allow list your `IpRule` uses;
- a crawler `TrustedBotRule` verified, when you pass its `is_verified`
  as `is_trusted_bot`.

## How the sync works

Each run reads the provider's list, compares it with the bans that should
be there and applies the difference, removals first, so lifted and
expired bans leave the list, and a failed run, an outage at the provider
or a hand edit is put right by the next run. Shieldon removes whatever it
did not put there, so **give Shieldon a list of its own**, blocked by one
WAF rule. No cloud SDK is needed: every provider is spoken to through the
standard library's HTTP client, AWS requests signed with Signature
Version 4 and Google's service account key with a built-in RSA signer.
Nothing here runs on the request path, so an outage at the edge never
slows your site.

## Setting it up

Run the sync from cron, for example every five minutes, on one server,
with the same rules store as your application:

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

- `EdgeProviders.from_settings()` builds a provider for each set of
  settings that is complete, and leaves out those whose settings are
  empty or missing. One that is set but malformed is left out and
  reported (an `InvalidEdgeSetting` naming the key at fault, to its
  `report` callable or the `shieldon.edge` logger), and the others still
  sync. The keys of each provider are listed under [Providers](#providers).
- `run()` never raises for a provider: each result says what changed
  (`added`, `removed`, `held`, `excluded`, `over_cap`) and, on failure,
  why (`error`), with the credentials redacted; `summary()` is one line.
- Run one sync at a time per list: hold a lock of your own if two
  servers could run it at once.
- To have a ban at the edge sooner than the next run, run the sync after
  a ban too, from a thread or your task queue, never in the request.

### Keeping each run

`SyncEdge` runs the same `EdgeSync` and keeps each run in an
`EdgeStateRepository` (`SqlEdgeStateRepository`), for a health check or
an admin page of your own; it dispatches `EdgeSynced`:

```python
from shieldon.actions.sync_edge import SyncEdge
from shieldon.storage.sql.sql_edge_state_repository import SqlEdgeStateRepository

state = SqlEdgeStateRepository(db)
results = SyncEdge(sync, state, clock)(dry_run=False)

for record in state.syncs():
    print(record.name, record.synced_at, record.held)
```

A dry run changes nothing and records nothing. The run-time settings
`edge.drivers`, `edge.max_entries`, `edge.never_block`, `edge.dry_run`,
`edge.skip_trusted_bots` and `edge.providers.<provider>.<field>` (the
fields below, credentials sealed; see
[Configuration](configuration.md#credentials)) hold the same choices,
should you let an administrator change them.

## Providers

The provider names are `cloudflare`, `aws`, `google` and `azure`. Each
section gives the setup with the least permissions, the settings
`EdgeProviders.from_settings()` reads, and the limits to keep
`max_entries` within.

### Cloudflare

One account-level **IP list**, used by one **WAF custom rule** on each
zone that should drop the clients.

1. Create a custom list of type IP in the account (Manage Account >
   Configurations > Lists), for example `shieldon_bans`. Use it for
   nothing else: the sync removes whatever it did not put there.
2. Add a WAF custom rule to the zone, expression `ip.src in $shieldon_bans`,
   action Block
   ([using lists in expressions](https://developers.cloudflare.com/waf/tools/lists/use-in-expressions/)).
3. Create an API token with the single permission **Account Filter Lists
   Edit** for that account.
4. Set `cloudflare_api_token`, `cloudflare_account_id` and
   `cloudflare_list_id` (32 hexadecimal characters each for the ids; the
   list id is in the list's URL in the dashboard).

Limits ([custom lists](https://developers.cloudflare.com/waf/tools/lists/custom-lists/)):

- An IP list takes IPv4 addresses and ranges from /8 to /32 and IPv6
  addresses and ranges from /12 to /128; wider ones are refused.
- List items across all custom lists: 10,000 on Free, Pro and Business,
  500,000 on Enterprise; one custom list on Free. Set `max_entries` below
  your plan's limit minus what other lists hold.
- At most 1,000,000 item changes, and at most 30,000 API requests that
  change items, in 12 hours. Every batch is one request; with the
  default batch of 1,000 and a run every five minutes neither limit is
  near.

### AWS WAF

Two **IP sets**, one `IPV4` and one `IPV6` (an IP set holds one address
version), each referenced by an IP set reference statement in a Block
rule of the web ACL. One provider keeps both; give it only one set and
the other version's bans are left out as unsupported.

1. Create the IP sets in the web ACL's Region (for CloudFront, scope
   `CLOUDFRONT` in `us-east-1`), for example `shieldon-v4` (IPv4) and
   `shieldon-v6` (IPv6), empty. Use them for nothing else.
2. Add a rule to the web ACL: "IP set" match on each set, action Block
   (or one rule with an OR statement over both).
3. Create an IAM identity for the sync with only this policy (the two
   ARNs are on each IP set's page):

   ```json
   {
     "Version": "2012-10-17",
     "Statement": [{
       "Effect": "Allow",
       "Action": ["wafv2:GetIPSet", "wafv2:UpdateIPSet"],
       "Resource": [
         "arn:aws:wafv2:us-east-1:123456789012:regional/ipset/shieldon-v4/a1b2c3d4-...",
         "arn:aws:wafv2:us-east-1:123456789012:regional/ipset/shieldon-v6/a1b2c3d4-..."
       ]
     }]
   }
   ```

   With `aws_scope` `CLOUDFRONT` the sets are global, so their ARNs read
   `arn:aws:wafv2:us-east-1:123456789012:global/ipset/shieldon-v4/...`.
4. Set `aws_access_key_id`, `aws_secret_access_key`, `aws_region`,
   `aws_ipv4_set_name` with `aws_ipv4_set_id`, `aws_ipv6_set_name` with
   `aws_ipv6_set_id`, and `aws_scope` (`REGIONAL`, the default, or
   `CLOUDFRONT`). With temporary credentials, also `aws_session_token`;
   they expire, so whatever runs the sync must refresh them.

The commercial and GovCloud (`us-gov-*`) Regions are supported; China
(`cn-*`) and isolated (`*-iso*-*`) Regions are refused as an `aws_region`
setting error. Addresses go out in CIDR notation (`192.0.2.44/32`).

Limits ([AWS WAF quotas](https://docs.aws.amazon.com/waf/latest/developerguide/limits.html)):
10,000 addresses in CIDR notation per IP set (fixed; the provider
refuses to write more, so keep `max_entries` within 10,000 per version);
100 IP sets per account and Region by default; one call per second to an
Update action and five per second to a Get action, per account and
Region, which the batch of 10,000 keeps a run well within.

### Google Cloud Armor

A Cloud Armor security policy rule holds only ten ranges, so bans go to
Network Security **address groups** referenced by one deny rule. A group
is IPv4 or IPv6, fixed at creation, as is its capacity, so the provider
keeps two, one per version (either may be left out). Address groups need
**Cloud Armor Enterprise** and work with global backend security policies
only.

1. Enable the Network Security API (`networksecurity.googleapis.com`).
2. Create the groups, for example:

   ```sh
   gcloud network-security address-groups create shieldon-v4 \
       --location global --type IPv4 --capacity 10000 --purpose CLOUD_ARMOR
   gcloud network-security address-groups create shieldon-v6 \
       --location global --type IPv6 --capacity 10000 --purpose CLOUD_ARMOR
   ```

3. Add a deny rule to the backend security policy, expression
   `evaluateAddressGroup('shieldon-v4', origin.ip) || evaluateAddressGroup('shieldon-v6', origin.ip)`.
4. Create a service account and a JSON key for it, and grant it, on the
   project, a custom role with only `networksecurity.addressGroups.get`,
   `networksecurity.addressGroups.update` and
   `networksecurity.operations.get`. The predefined Compute Network Admin
   role also works, but grants much more.
5. Set `google_credentials` (the JSON key itself, or the path of the file
   holding it, readable by the sync only), `google_ipv4_group` and/or
   `google_ipv6_group`, and optionally `google_project_id` (the key's
   `project_id` by default) and `google_location` (`global`).

Limits ([quotas](https://docs.cloud.google.com/armor/quotas)): a group
holds up to the capacity set at its creation, at most 150,000 IPv4 or
50,000 IPv6 ranges; one call changes at most 50,000 IPv4 or 20,000 IPv6
ranges. Keep `max_entries` within the groups' capacity; past it Google
refuses the change and the result says so.

### Azure WAF

Custom rules with an `IPMatch` condition in a **Front Door** or an
**Application Gateway** WAF policy. The provider owns the rules named
`{prefix}1`, `{prefix}2`, ... (`ShieldonBans1`, ... by default) with the
priorities from `azure_first_priority` up (90 to 99 by default), and
leaves every other rule and setting of the policy as it reads it. One
rule holds at most 600 ranges, so the bans are split across as many rules
as they need, up to `azure_max_rules` (10 by default).

1. Create (or pick) the WAF policy associated with the Front Door
   endpoint or the Application Gateway. Keep the priorities
   `azure_first_priority` to `azure_first_priority + azure_max_rules - 1`
   free: the sync refuses to run while another rule holds one.
2. Register an app in Entra ID, create a client secret for it, and give
   its service principal, on the policy only, a custom role with:
   - Front Door: `Microsoft.Network/frontDoorWebApplicationFirewallPolicies/read`
     and `/write`;
   - Application Gateway: `Microsoft.Network/ApplicationGatewayWebApplicationFirewallPolicies/read`
     and `/write`.
3. Set `azure_tenant_id`, `azure_client_id`, `azure_client_secret`,
   `azure_subscription_id`, `azure_resource_group`, `azure_policy_name`,
   `azure_policy_type` (`front_door`, the default, or
   `application_gateway`), and optionally `azure_rule_prefix`,
   `azure_first_priority`, `azure_max_rules`, `azure_values_per_rule`,
   `azure_match_variable` and `azure_ipv6` (below).

The address a rule compares:

- Front Door has `SocketAddr`, the address that connected to Front Door,
  and `RemoteAddr`, the original client address, usually from
  `X-Forwarded-For`, which the client can write. The provider uses
  `SocketAddr` by default, one a banned client cannot change.
  `azure_match_variable` must agree with the header Shieldon reads the
  client IP from: with `SocketAddr`, read `X-Azure-SocketIP` (what
  `VisitorFactory.for_edge(TrustedEdge.AZURE)` reads), never
  `X-Azure-ClientIP`, or Shieldon bans an address the client wrote and
  the edge rule compares another. Set `RemoteAddr` only when a trusted
  proxy sits in front of Front Door and Shieldon reads the address it
  forwards.
- Application Gateway rules compare `RemoteAddr`, the address of the
  connection, and its `IPMatch` takes IPv4 only; IPv6 bans are left out
  as unsupported.
- The Front Door references do not say whether `IPMatch` takes IPv6, so
  IPv6 bans are left out there too unless `azure_ipv6` is set; try it on
  your policy before you set it, since a refused write stops the IPv4
  bans as well.

Limits: 100 custom rules per policy on both, shared with your own rules;
600 IP ranges per custom rule (Front Door) and 540 per match condition on
Application Gateway (600 with CRS 3.2 or DRS). `azure_values_per_rule` is
600 on Front Door and 540 on Application Gateway by default (at most
600), and Application Gateway priorities run from 1 to 100. The provider
refuses to write more than `azure_max_rules` x `azure_values_per_rule`
entries (6,000 or 5,400 by default); keep `max_entries` within it.

## The real client IP behind an edge

Behind an edge, the connection comes from the edge: every ban would fall
on the edge's address. Build the visitors with
`VisitorFactory.for_edge()` and pass it to the middleware. Shieldon then
reads the client from the edge's header, only when the connection comes
from the edge's published ranges (or the `proxies` you list, such as your
own load balancer between the edge and the server), walking
`X-Forwarded-For` from the right. One edge at a time: the edges send
different headers.

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.edge_ranges import EdgeRanges
from shieldon.http.visitor_factory import VisitorFactory
from shieldon.middleware import AsgiMiddleware

visitors = VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE, proxies=["10.0.0.0/8"])
app = AsgiMiddleware(app, guard, visitors)

# With ranges refreshed into a directory of your own (below):
visitors = VisitorFactory.for_edge(
    TrustedEdge.CLOUDFLARE, EdgeRanges.load(TrustedEdge.CLOUDFLARE, "/var/lib/myapp/edge-ranges")
)
```

| Edge | Header | Ranges trusted |
|---|---|---|
| `TrustedEdge.CLOUDFLARE` | `CF-Connecting-IP` | Cloudflare's IP ranges |
| `TrustedEdge.AWS` | `X-Forwarded-For` | CloudFront's origin-facing servers (`CLOUDFRONT_ORIGIN_FACING`) |
| `TrustedEdge.GOOGLE` | `X-Forwarded-For`, less the load balancer's own address | `130.211.0.0/22`, `35.191.0.0/16`, `2600:2d00:1:1::/64` |
| `TrustedEdge.AZURE` | `X-Azure-SocketIP` | the `AzureFrontDoor.Backend` service tag |

- Google's load balancer appends `client, load-balancer` to
  `X-Forwarded-For`, so the factory skips one entry after each hop from
  Google's ranges, and only then.
- `X-Azure-SocketIP` is the address Front Door's `SocketAddr` rules
  compare; the client-writable `X-Azure-ClientIP` is never read.
- An AWS Application Load Balancer has no published ranges: add its
  subnets to `proxies`. Behind CloudFront and an ALB, the factory trusts
  both.
- The ranges ship with Shieldon, with their publication date, and are
  never fetched on a request. To use fresher ones, fetch Cloudflare's or
  AWS's list (`EdgeRanges.SOURCES`) from a weekly job, parse it with
  `EdgeRanges.parse(edge, body)` and save it with
  `EdgeRanges.write(edge, ranges, updated, source, directory)`; Azure's
  service tags file moves every week and is downloaded by hand
  (`EdgeRanges.AZURE_DOWNLOAD`). `EdgeRanges.load(edge, directory)`
  prefers that file to the shipped data. Google documents its ranges in
  prose only, so they change with a Shieldon release.

```python
from datetime import UTC, datetime

from shieldon.http_client.message import HttpRequest

edge = TrustedEdge.CLOUDFLARE
response = UrllibClient(timeout=10).send(HttpRequest("GET", EdgeRanges.SOURCES[edge.value]))
ranges = EdgeRanges.parse(edge, response.body.decode())
EdgeRanges.write(
    edge, ranges, datetime.now(UTC).date().isoformat(), EdgeRanges.SOURCES[edge.value], "/var/lib/myapp/edge-ranges"
)
```

The edge's header covers Shieldon's own `Visitor` only: configure your
framework's proxy handling too (Werkzeug's `ProxyFix`, Django's
`SECURE_PROXY_SSL_HEADER`, Uvicorn's `--forwarded-allow-ips`) for the rest
of the app. With a load balancer between the edge and your app, see
[Running on several servers](several-servers.md#trusted-proxies-behind-a-load-balancer-and-an-edge).

## See also

- [fail2ban](fail2ban.md): blocking on a single server reached directly,
  without an edge.
- [Bans, allows and the clean-up](actions.md): the bans that are pushed.
