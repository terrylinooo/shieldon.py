# Extending

[All documentation](README.md)

Shieldon is built to be extended at a few well-known points. This page
covers writing a stage of your own and describing it, asking for a ban
from a stage, adding a CAPTCHA driver, adding run-time settings, and
replacing the stores.

## Your own stage

A stage is any object with `inspect(visitor)`, returning a `Verdict` or
`None` (the `shieldon.inspection.stage.Stage` contract). Put it in the
pipeline where it belongs. Give it a `reset(visitor)` method too
(`Resettable`) if it counts per visitor, so a solved CAPTCHA starts its
count over. Give its verdicts `Reason.CUSTOM_RULE` and say which rule
matched in the detail: the logs show both, and the built-in reasons stay
for the built-in stages.

```python
from shieldon.enums.reason import Reason
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor


class BlockWpLoginProbes:
    def inspect(self, visitor: Visitor) -> Verdict | None:
        if visitor.path.startswith("/wp-login.php"):
            return Verdict.deny(Reason.CUSTOM_RULE, "probe for WordPress")
        return None


pipeline = InspectionPipeline(
    [IpRule(allow=config.IP_ALLOW), RuleListRule(rules, clock), BlockWpLoginProbes()]
)
```

Return `None` to let the next stage decide. When no stage decides, the
pipeline's verdict is `Verdict.undecided_allow()`, whose action is
`Action.ALLOW`: test a verdict with `is_allowed()` or its `action`, never
by comparing it with `Verdict.allow()`.

A stage runs on every request, in the request's thread: keep it cheap,
and keep anything slow (a database, DNS) behind a cache. It must not
raise for a request it cannot place; a stage that raises fails the
request, as the firewall fails closed.

### Describing your stage

To give it a name, a description, its options and what it decides,
subclass `DescribedStage` instead: its class method `describe()` is read
without building the stage, so a stage that is off costs nothing. The id
is what a stored order names (a lowercase letter, then lowercase
letters, digits, `_`, `.` and `-`, at most 64), so keep it once released;
the [order check](rule-components.md#the-order-check) judges the stage by
its kind, verdicts and cost.

```python
from shieldon.enums.action import Action
from shieldon.enums.stage_cost import StageCost
from shieldon.enums.stage_kind import StageKind
from shieldon.inspection.described_stage import DescribedStage
from shieldon.inspection.stage_description import StageDescription


class BlockCountries(DescribedStage):
    def __init__(self, country_of, blocked: set[str]) -> None:
        self._country_of = country_of  # your GeoIP lookup: an address to a country code
        self._blocked = blocked

    @classmethod
    def describe(cls) -> StageDescription:
        return StageDescription(
            id="app.countries",
            name="Countries",
            description="Denies requests from the blocked countries. One GeoIP lookup in memory.",
            kind=StageKind.RULE,
            verdicts=[Action.DENY],
            cost=StageCost.MEMORY,
            settings=["app.countries."],
            translations={"zh_TW": {"name": "國家"}},
        )

    def inspect(self, visitor: Visitor) -> Verdict | None:
        country = self._country_of(visitor.ip)
        if country in self._blocked:
            return Verdict.deny(Reason.CUSTOM_RULE, f"country {country}")
        return None


stage = BlockCountries(lambda ip: "XX", {"XX"})
```

`settings` lists the key prefixes of the run-time settings that are its
options ([your own settings](#your-own-settings)), for an admin page of
your own to show next to the stage. `StageCost.MEMORY` tells
`PipelineTrial` it may run the stage on a sample request; say it only
when the stage reads the request alone and keeps nothing.

### Asking for a ban

A stage can ask the firewall to ban the visitor, as the honeypot and the
scanner probes do: return
`Verdict.deny(reason, ban=BanRequest.for_seconds(3600))` (or
`BanRequest.for_good()`), and describe it with `bans=True` so the order
check warns when it runs above a stage that lets visitors through.
`BanRequest.for_seconds(3600).waiting_for(3, 600)` waits for the third
such request from the address within 600 seconds, counted in the counter
store you give `RequestedBans`. An internal address is never banned, nor
a manual ban replaced. The ban is [alerted](alerts.md) as `stage_ban`; a
ban for good is pushed to the [edge firewalls](edge-firewalls.md).

```python
from shieldon.inspection.ban_request import BanRequest
from shieldon.rules.requested_bans import RequestedBans


class BanXmlRpc:
    def inspect(self, visitor: Visitor) -> Verdict | None:
        if visitor.normalized_path == "/xmlrpc.php" and visitor.method == "POST":
            ban = BanRequest.for_seconds(3600).waiting_for(3, 600)
            return Verdict.deny(Reason.CUSTOM_RULE, "xmlrpc", ban=ban)
        return None


firewall = Firewall(
    InspectionPipeline([IpRule(allow=config.IP_ALLOW), RuleListRule(rules, clock), BanXmlRpc()]),
    requested_bans=RequestedBans(rules, clock, counters),
)
```

## Your own CAPTCHA

A driver is any object with `form(visitor, options)`, returning the HTML
of the fields to put in the challenge form, and `verify(visitor, input)`,
saying whether the posted fields solve it (the `CaptchaInterface`
contract). Subclass `HasStyles` (one method, `styles()`) when its form
needs a stylesheet; the middleware puts it in the challenge page's
`<head>`. Give it to `Guard` as any other driver:

```python
from collections.abc import Mapping

from shieldon.captcha.form_options import FormOptions


class QuestionCaptcha:
    """A question only a person who read the page could answer."""

    def form(self, visitor: Visitor, options: FormOptions) -> str:
        label = options.text("question.label", "What is the name of this site?")
        return f'<label>{label} <input name="answer" required></label>'

    def verify(self, visitor: Visitor, input: Mapping[str, object]) -> bool:
        return str(input.get("answer", "")).strip().lower() == "example"


guard = Guard(firewall, captcha=QuestionCaptcha(), resolve=ResolveChallenge(rules, pipeline))
```

A real driver binds its answer to the visitor and spends it once, as the
self-hosted drivers do with their signed tokens and the counter store;
escape whatever it puts in the form.

## Your own settings

Add settings to the schema to make your own options editable at run
time, checked as Shieldon's are:

```python
from shieldon.enums.setting_type import SettingType
from shieldon.settings.setting import Setting
from shieldon.settings.settings_schema import SettingsSchema

schema = SettingsSchema.defaults().with_settings(
    Setting("app.countries.blocked", SettingType.STRINGS),
    Setting("app.max_items", SettingType.INT, min=1, max=10),
)
```

Give the schema to `Settings.resolve()` and `UpdateSettings`; see
[Run-time settings](configuration.md#run-time-settings).

## Other stores

Every store is a contract (a `typing.Protocol` in `shieldon.contracts`),
so a store of your own needs no base class:

| Contract | Shieldon's | What it keeps |
|---|---|---|
| `RuleRepository` | `SqlRuleRepository`, `InMemoryRuleRepository` | Bans and allows. |
| `LogRepository` | `SqlLogRepository`, `InMemoryLogRepository` | Blocked requests. |
| `SettingsRepository` | `SqlSettingsRepository`, `InMemorySettingsRepository` | Run-time settings. |
| `EdgeStateRepository` | `SqlEdgeStateRepository`, `InMemoryEdgeStateRepository` | The edge sync's runs. |
| `CounterStore` | `SqlCounterStore`, `CacheCounterStore`, `InMemoryCounterStore` | Counters and pools. |
| `Cache` | none: write one over your cache, see [Storage](storage.md#a-cache-of-your-own) | What `CacheCounterStore` and `CachedResolver` keep. |
| `ComponentRepository` | none | [Components](rule-components.md#components-built-from-data). |
| `HostnameResolver` | `SystemResolver`, `CachedResolver` | DNS lookups. |
| `EventDispatcherInterface` | `EventDispatcher` | Events: any object with `dispatch(event)`. |

The test suite runs the same contract tests on every store Shieldon
ships; run them on yours too, from the package's repository.

## See also

- [How it works](how-it-works.md): the pipeline your stage joins.
- [Rule components](rule-components.md): the order check and the dry run.
- [PORTING.md](../../PORTING.md): how the port follows the PHP source.
