# Bans, allows and the clean-up

[All documentation](README.md)

What an administrator does (ban an address, lift a ban, allow one, prune
what expired) is an *action*: a small class you build once with its
stores and call with the request's values. The actions dispatch an event
for each change, so [alerts](alerts.md), logs and the
[edge sync](edge-firewalls.md) follow. This page covers bans and allows,
reading the stored rules and the logs, and the clean-up. The PHP package
offers the same through its admin panel, Artisan commands and REST API;
here you call them from your own admin views, scripts or a shell.

## Bans and allows

```python
from shieldon.actions.allow_ip import AllowIp
from shieldon.actions.ban_ip import BanIp
from shieldon.actions.reset_counters import ResetCounters
from shieldon.actions.revoke_allow import RevokeAllow
from shieldon.actions.unban_ip import UnbanIp
from shieldon.dispatch.event_dispatcher import EventDispatcher

events = EventDispatcher()  # or the one your alerts listen to

BanIp(rules, clock, events)("203.0.113.7")  # for good
BanIp(rules, clock, events)("203.0.113.8", 86400)  # for a day
UnbanIp(rules, events)("203.0.113.8")  # the lifted ban, or None
AllowIp(rules, clock, events)("198.51.100.7")  # skips every later stage
RevokeAllow(rules, events)("198.51.100.7")  # the revoked allow, or None
ResetCounters(pipeline, events)("192.0.2.10")  # the filters start counting over
```

- A ban replaces any rule the address had, an allow included, and the
  other way round. `UnbanIp` leaves an allow alone and `RevokeAllow` a
  ban.
- Each raises `ValueError` for an address that is not valid, or a
  duration outside one second to a hundred years (leave it out for good).
- A manual ban is refused, not challenged: a CAPTCHA cannot lift it. It
  is pushed to the [edge firewalls](edge-firewalls.md), with or without
  an expiry.
- After `UnbanIp` the filters may still challenge the address for what
  they counted; `ResetCounters` starts those counts over.
- `KeepOffEdge(update)(["198.51.100.7"])` adds addresses to
  `edge.never_block`, so the next edge sync takes them off every
  provider while the firewall still bans them.
- `ArrangePipeline` stores a new order of the stages; see
  [Rule components](rule-components.md#changing-the-order-at-run-time).

## The stored rules

The rule repository lists what it holds, for an admin page of your own:

```python
from shieldon.enums.rule_type import RuleType

for rule in rules.list(RuleType.DENY, limit=50):
    print(rule.ip, rule.reason.value, rule.expires_at)

print(rules.count(RuleType.TEMPORARY_DENY), "temporary bans")
print(rules.find("203.0.113.7"))  # the rule of one address, or None
```

## Logging blocked requests

Shieldon writes no log by itself: the `Firewall` dispatches
`VisitorBlocked` for each blocked request, and you decide where it goes.
To keep the logs the PHP package keeps, in the same table, append a
`LogEntry` to a `SqlLogRepository`:

```python
from shieldon.events.visitor_blocked import VisitorBlocked
from shieldon.logs.log_entry import LogEntry
from shieldon.logs.log_query import LogQuery
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

logs = SqlLogRepository(db)


def log_blocked(event: VisitorBlocked) -> None:
    logs.append(LogEntry.from_verdict(event.visitor, event.verdict, event.occurred_at))


events = EventDispatcher({VisitorBlocked: [log_blocked]})
firewall = Firewall(pipeline, events, TemporaryBans(rules, clock, seconds=3600))

for entry in logs.query(LogQuery(ip="203.0.113.7", limit=20)):
    print(entry.occurred_at, entry.action.value, entry.reason, entry.path)
```

The listener runs during the request. During an attack that is one write
per blocked request; to keep it off the request path, hand the event to
a queue or a thread of your own instead.

## The clean-up

Schedule it on one server, never on the request path:

```python
from shieldon.actions.prune_expired import PruneExpired

pruned = PruneExpired(rules, logs, clock, events)(log_days=30)
print(pruned.rules, pruned.logs)  # what was deleted
counters.prune()  # SqlCounterStore: expired counters
```

`log_days=None` keeps every log entry; otherwise it is 1 to 36,500. It
dispatches `ExpiredPruned`. With several servers, run it on one, or hold
a lock of your own around it; see
[Running on several servers](several-servers.md).

## Events

Every action dispatches its event through the dispatcher you give it:

| Event | When |
|---|---|
| `VisitorBlocked` | The firewall blocked a request (any verdict but allow). |
| `IpBanned` | An address was banned: by `BanIp` (`manual` is true), a temporary ban, or a ban a stage asked for. |
| `BanEscalated` | A temporary ban became permanent ([escalation](how-it-works.md#bans)). |
| `IpUnbanned`, `IpAllowed`, `AllowRevoked` | `UnbanIp`, `AllowIp`, `RevokeAllow`. |
| `CaptchaPassed` | A visitor solved the CAPTCHA (`ban_lifted` says whether a ban was lifted). |
| `CountersReset` | `ResetCounters`. |
| `ExpiredPruned` | `PruneExpired`. |
| `SettingsUpdated` | `UpdateSettings` stored or forgot settings. |
| `EdgeSynced` | `SyncEdge` ran. |

`shieldon.dispatch.event_dispatcher.EventDispatcher` takes maps of event
classes to listeners, and runs them in order. Any object with
`dispatch(event)` will do instead, such as an adapter to your
framework's signals.

## See also

- [Alerts](alerts.md): the listeners that send ban alerts.
- [fail2ban](fail2ban.md): a listener that writes permanent bans to a
  log.
- [Storage](storage.md).
