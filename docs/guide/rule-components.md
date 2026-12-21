# Rule components

[All documentation](README.md)

In the PHP package, the admin panel's Rule components page orders the
inspection stages, switches them on and off and builds new components
without code. The Python port has no panel, but it ships every piece that
page stands on, so you can offer the same to your own administrators or
keep it in code. This page covers where the order comes from, the order
check that judges an order, changing the order at run time, the
components built from data, and the dry run that tries a request against
the pipeline. For the stages themselves, see
[How it works](how-it-works.md).

## Where the order comes from

The simplest pipeline is the list you give `InspectionPipeline`: the
stages run in that order, and a stage you leave out costs nothing. To let
the order change without a deploy, describe the pipeline as a
`PipelineLayout` instead: the stages you configure, Shieldon's own stages
(`BuiltinStages.CLASSES`), and your components, with what was stored over
them in three run-time settings:

- `pipeline.order`: the order, stored only once it differs from the
  default.
- `pipeline.enabled` and `pipeline.disabled`: the stages switched on, or
  off, against their default. A stage never switched keeps following the
  configuration.

They are merged with the configuration whenever you arrange the layout:

- With nothing stored, the configured stages run in their order.
  Shieldon's own stages that the configuration leaves out are listed too,
  switched off, after the built-in stage before them in the default order;
  the components come before the first filter, switched off.
- A stored order is kept. A stage added since (a class added to the
  configuration, a new component) is placed after the stage before it in
  the default order; a stage that is gone is left out and listed in
  `layout.unknown`.
- A stage in `pipeline.disabled` is off, one in `pipeline.enabled` is on,
  and any other is on when the configuration lists it.

```python
from shieldon.components.component_stage import ComponentStage
from shieldon.enums.stage_source import StageSource
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.inspection.rules.trusted_bot_rule import TrustedBotRule
from shieldon.pipeline.builtin_stages import BuiltinStages
from shieldon.pipeline.pipeline_entry import PipelineEntry
from shieldon.pipeline.pipeline_layout import PipelineLayout
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.settings.settings import Settings
from shieldon.settings.settings_schema import SettingsSchema
from shieldon.storage.sql.sql_settings_repository import SqlSettingsRepository

schema = SettingsSchema.defaults()
store = SqlSettingsRepository(db)
settings = Settings.resolve({}, store.all(), schema)

# How each stage is built when it is switched on.
factories = {
    IpRule: lambda: IpRule(allow=config.IP_ALLOW),
    RuleListRule: lambda: RuleListRule(rules, clock),
    ProbeRule: lambda: ProbeRule(ProbeCatalogue(DefaultCatalogue.groups())),
    UserAgentRule: lambda: UserAgentRule(deny=["Ahrefs", "MJ12bot"]),
    FrequencyFilter: lambda: FrequencyFilter(counters, clock, per_second=5, per_minute=60),
}


def entry(stage_class: type) -> PipelineEntry:
    return PipelineEntry(stage_class.describe(), StageSource.BUILTIN, True, stage_class)


layout = PipelineLayout.arrange(
    [entry(stage_class) for stage_class in factories],  # configured, in this order
    [entry(stage_class) for stage_class in BuiltinStages.CLASSES],
    [],  # components, below
    settings.get("pipeline.order"),
    settings.strings("pipeline.enabled"),
    settings.strings("pipeline.disabled"),
)


def build(entry: PipelineEntry):
    if entry.component is not None:
        return ComponentStage(entry.component)
    return factories[entry.stage_class]()


pipeline = InspectionPipeline([build(entry) for entry in layout.enabled()])
```

Only the stages switched on are built, so a stage that is off never
runs its constructor, and its broken options cannot break a request.
`layout.entries` lists every stage, on or off, with its description (a
name, what it decides, what it costs on a request), which is what an
admin page of your own would show. Give the `PipelineEntry` of a stage of
your own the source `StageSource.APP`.

## The order check

`OrderJudge().judge(layout, temporary_bans)` judges the stages switched
on, in order, and returns its findings; `finding.is_error()` says which
must be refused. Only stages that say what they are
([`DescribedStage`](extending.md#describing-your-stage)) are judged.

```python
from shieldon.pipeline.order_judge import OrderJudge

for finding in OrderJudge().judge(layout, temporary_bans=True):
    print(finding.severity().value, finding.problem.value, finding.stage, finding.other)
```

Some rules apply to any stage, from what it says it does:

| Finding | Kind | Why |
|---|---|---|
| A stage that can allow runs below a filter | error for Shieldon's own stages, warning for a component or an app stage | The visitor it lets through is counted, and may be challenged, first. A component may mean it (count everyone, then let an API past the cookie check). |
| A stage that denies or challenges (not a filter, and that cannot allow) runs below a filter | warning | The request is counted first, and the filter may challenge or ban it instead. |
| A DNS lookup that cannot allow runs before a cheaper stage that denies | warning | The request the cheap stage would deny costs a lookup. |
| Every stage is off | warning | Every request is let through. |

Others guard what an administrator expects of Shieldon's own stages, by
their id:

| Finding | Kind | Why |
|---|---|---|
| The stored rules (`rule_list`) run below a stage that blocks (not a filter), other than the IP rule and a stage that can allow (the next row) | error | An address allowed with `AllowIp` can still be blocked. |
| A stage that can allow, other than the IP rule, runs above the stored rules | error for the trusted crawlers, warning for a component or an app stage | Who it lets in skips the manual and temporary bans. |
| The IP rule (`ip`) runs below a stage that blocks, other than the stored rules | error | Its allow list no longer wins. |
| The stored rules run above the IP rule | warning | A ban wins over the IP allow list. |
| A component or an app stage that can allow runs above the IP rule | warning | Who it lets in skips the IP deny list. |
| A stage that blocks (not a filter) and cannot allow, other than the IP rule, the stored rules and a stage that asks for bans, runs above the trusted crawlers | warning | A real search engine it matches is blocked before it is verified. |
| A stage that asks for bans (the honeypot, the scanner probes) runs above a stage that can allow, other than the IP rule and the stored rules | warning | Whoever that stage would let in, such as a trusted crawler, is banned instead. |
| The online limit runs without the frequency filter above it | warning | A bot dropping its cookie takes a seat on every request. |
| The stored rules are off while temporary bans are on | warning | Bans are stored and nothing acts on them. |

So keep the [honeypot](honeypot.md#where-it-sits-in-the-order) and the
[scanner probes](scanner-probes.md#hits-that-do-not-ban) below the IP
rule, the stored rules and the trusted crawlers.

The warnings that loosen the firewall (a component or an app stage that
can allow above the stored rules or the IP rule, the stored rules off
while temporary bans are on, every stage off) say so through
`finding.problem.needs_confirmation()`: an admin page of your own should
ask for the password again before it saves them, as the PHP panel does.

## Changing the order at run time

`ArrangePipeline` stores a new order and switches: the judge runs first,
an order with an error raises `PipelineRefused` (its `findings` say why)
and nothing is stored; otherwise only what differs from the configuration
is written through [`UpdateSettings`](configuration.md#changing-a-setting),
so every server reads it from the next request on:

```python
from shieldon.actions.arrange_pipeline import ArrangePipeline
from shieldon.actions.update_settings import UpdateSettings
from shieldon.pipeline.pipeline_refused import PipelineRefused

update = UpdateSettings(store, schema, {})
order = layout.ids()  # every stage id, once, in the new order
# Every stage to switch off: those off now, and the user agent rule.
disabled = [entry.id() for entry in layout.entries if not entry.enabled] + ["user_agent"]

try:
    layout, warnings = ArrangePipeline(update)(layout, order, disabled, temporary_bans=True)
except PipelineRefused as refused:
    print([finding.problem.value for finding in refused.findings])
```

`order` names every stage once and `disabled` every stage that is off
afterwards; any stage it leaves out is switched on.

`layout.reset()` gives the layout with nothing stored, and
`layout.to_settings()` the values to store and the keys to forget for a
layout of your own. Two people saving at once can each pass the check
alone; hold a lock of your own around the change if your admin page
allows that.

## Components built from data

A component is a stage built from data rather than code: a name, what it
is for, one to 20 conditions, whether a request must meet all of them or
any, then allow, deny or challenge it. `ComponentStage` runs it at its
own place in the pipeline, as `component:<id>`. A condition reads the
path (is, starts with, matches a pattern), the method, a header (is sent,
is, contains), the user agent (contains, is) or the address (in an IPv4
or IPv6 range), and can be negated.

```python
import json

from shieldon.components.component import Component
from shieldon.components.condition import Condition
from shieldon.enums.component_action import ComponentAction
from shieldon.enums.component_match import ComponentMatch
from shieldon.enums.condition_field import ConditionField
from shieldon.enums.condition_operator import ConditionOperator

admin = Component(
    1,
    "Admin area",
    "Challenges the admin area from outside the office.",
    ComponentMatch.ALL,
    ComponentAction.CHALLENGE,
    [
        Condition(ConditionField.PATH, ConditionOperator.PREFIX, "/admin"),
        Condition(ConditionField.IP, ConditionOperator.IN_RANGE, "203.0.113.0/24", negate=True),
    ],
)

# The same component, as stored: to_dict() and from_dict() are JSON-safe.
stored = json.dumps(admin.to_dict())
admin = Component.from_dict(json.loads(stored), id=1)

pipeline = InspectionPipeline(
    [IpRule(allow=config.IP_ALLOW), RuleListRule(rules, clock), ComponentStage(admin)]
)
```

`Component.from_dict()` checks everything and raises `InvalidComponent`
(a `ValueError` whose `field` names what is wrong) for data that does not
fit, such as a row edited by hand. To take part in a layout, give each
one a `PipelineEntry(component.describe(), StageSource.PANEL, False,
component=component)`; a new component starts switched off. Keep them in
a store of your own behind the `ComponentRepository` contract (at most
100, `Component.MAX_COMPONENTS`).

### How a path is matched

- A request's path is read two ways, both decoded once: as a router
  matches it (`Visitor.router_path`: the trailing `/` trimmed, then
  decoded, so a leading `//`, `.`, `..` and an encoded `/` stay), and
  resolved (`Visitor.normalized_path`), with them collapsed. So
  `/%61dmin` and `/admin/` are `/admin` either way, while `/x/../admin`,
  `//admin` and `/admin%2F` are other routes to a router and `/admin`
  resolved. Since an allow needs both readings, that errs on the safe
  side. "Starts with" never counts an empty segment as below the path,
  so `/webhooks//x` is not under `/webhooks`.
- A component that denies or challenges matches when its conditions hold
  on either reading, so `/x/../admin` is still blocked by a deny on
  `/admin`; one that allows matches only when they hold on both, so
  `/x/../webhooks` or `/webhooks/../admin` cannot borrow an allow written
  for `/webhooks`. A negated path condition follows the same rule.
- A condition's path is written resolved (decoded, without `//`, `.`,
  `..` or a trailing `/`).
- "Is" compares the whole path; "starts with" stops at a segment, so
  `/webhooks` matches `/webhooks` and `/webhooks/github` but not
  `/webhooksevil`; a pattern's `*` stands for any run of characters, `/`
  included.
- A method of `GET` also matches `HEAD`, which every framework answers as
  a `GET`.

There are no regular expressions, so a condition cannot be made slow; a
pattern holds at most 8 `*`. A request a component blocks gets the reason
`custom_rule` and the component's name as the detail. Components cannot
read the query string or the body (a `Visitor` holds neither). For
anything a condition cannot express, write a
[stage of your own](extending.md#your-own-stage).

## Try a request

`PipelineTrial` runs a sample request through a layout and says which
stage would decide it and why. Only the stages checked in memory run (the
IP, user agent and header rules, the honeypot, the scanner probes, the
components, and a stage of yours that says so): the stored rules, the
trusted crawlers, the reverse DNS rule and the filters are skipped, so a
try counts, stores and looks up nothing.

```python
from shieldon.inspection.visitor import Visitor
from shieldon.pipeline.pipeline_trial import PipelineTrial

result = PipelineTrial(build).run(layout, Visitor("198.51.100.7", "curl/8.0", path="/.env"))

print(result["stage"], result["verdict"].action.value)  # probes deny
print(result["skipped"])  # the stages a real request could have been decided at first
for step in result["steps"]:
    print(step.stage, step.outcome.value)
```

## See also

- [How it works](how-it-works.md): the stages and their verdicts.
- [Extending](extending.md): stages of your own, which take part in the
  layout and the check.
- [Configuration](configuration.md#run-time-settings): the settings the
  layout reads.
