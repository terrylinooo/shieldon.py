"""Shieldon's own stages, built from the settings in force."""

from collections.abc import Callable
from typing import final

from shieldon.honeypot.trap_file import TrapFile
from shieldon.inspection.filters.cookie_filter import CookieFilter
from shieldon.inspection.filters.frequency_filter import FrequencyFilter
from shieldon.inspection.filters.multi_session_filter import MultiSessionFilter
from shieldon.inspection.filters.referer_filter import RefererFilter
from shieldon.inspection.filters.session_limit_filter import SessionLimitFilter
from shieldon.inspection.rules.header_rule import HeaderRule
from shieldon.inspection.rules.honeypot_rule import HoneypotRule
from shieldon.inspection.rules.ip_rule import IpRule
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.inspection.rules.rdns_rule import RdnsRule
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.rules.trusted_bot import TrustedBot
from shieldon.inspection.rules.trusted_bot_rule import TrustedBotRule
from shieldon.inspection.rules.user_agent_rule import UserAgentRule
from shieldon.inspection.stage import Stage
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.pipeline.builtin_stages import BuiltinStages
from shieldon.pipeline.pipeline_layout import PipelineLayout
from shieldon.pipeline.stage_context import StageContext
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.rules.escalation import Escalation


@final
class StageFactory:
    """Shieldon's own stages, built from the settings in force (PHP: Inspection\\StageFactory).

    Each built-in stage from its section of the settings (the configuration
    with what the panel stored over it) and the firewall's stores in
    ``context``, as the PHP package builds them from its container. What
    ``RunningPipeline`` builds for a built-in stage the app gives no
    factory of, and what the panel's tester and probe pages read.
    """

    __slots__ = ("_context",)

    def __init__(self, context: StageContext) -> None:
        self._context = context

    def build(self, stage: type) -> Stage:
        """The built-in stage ``stage`` (a class of ``BuiltinStages.CLASSES``).

        ValueError for any other class.
        """
        layout = self._context.layout
        builders: tuple[tuple[type, Callable[[], Stage]], ...] = (
            (IpRule, self.ip_rule),
            (RuleListRule, self.rule_list_rule),
            (TrustedBotRule, self.trusted_bot_rule),
            (
                HoneypotRule,
                lambda: self.honeypot_rule(crawlers_checked_before(layout, BuiltinStages.HONEYPOT)),
            ),
            (
                ProbeRule,
                lambda: self.probe_rule(crawlers_checked_before(layout, BuiltinStages.PROBES)),
            ),
            (UserAgentRule, self.user_agent_rule),
            (HeaderRule, self.header_rule),
            (RdnsRule, self.rdns_rule),
            (FrequencyFilter, self.frequency_filter),
            (CookieFilter, self.cookie_filter),
            (RefererFilter, self.referer_filter),
            (MultiSessionFilter, self.multi_session_filter),
            (SessionLimitFilter, self.session_limit_filter),
        )

        # By identity: a subclass of a built-in stage is an app's.
        for cls, builder in builders:
            if cls is stage:
                return builder()

        msg = f"{stage.__qualname__} is not one of Shieldon's own stages."
        raise ValueError(msg)

    def ip_rule(self) -> IpRule:
        settings = self._context.settings

        return IpRule(
            settings.strings("rules.ip.allow"),
            settings.strings("rules.ip.deny"),
            settings.boolean("rules.ip.deny_all", False),
        )

    def rule_list_rule(self) -> RuleListRule:
        """The stored rules, with ``bans.escalation`` when it is on."""
        settings = self._context.settings
        escalation = (
            Escalation(
                settings.integer("bans.escalation.attempts", 10),
                settings.integer("bans.escalation.within", 5),
                settings.integer("bans.escalation.reset_after", 1800),
            )
            if settings.boolean("bans.escalation.enabled", False)
            else None
        )

        return RuleListRule(self._context.rules, self._context.clock, escalation)

    def trusted_bot_rule(self) -> TrustedBotRule:
        settings = self._context.settings
        prefix = "rules.trusted_bots"

        return TrustedBotRule(
            self._context.resolver,
            self._context.counters,
            self._context.clock,
            self.trusted_bots(),
            deny_impostors=settings.boolean(f"{prefix}.deny_impostors", True),
            lookups_per_client=settings.integer(f"{prefix}.lookups_per_client", 10),
            lookups_total=settings.nullable_integer(f"{prefix}.lookups_total", 100),
            ipv6_prefix=self._ipv6_prefix(),
            remember_verified=settings.integer(f"{prefix}.remember_verified", 3600),
            remember_impostors=settings.integer(f"{prefix}.remember_impostors", 300),
        )

    def honeypot_rule(self, crawlers_checked: bool) -> Stage:
        """The honeypot, its traps the file ``honeypot.file`` names.

        Without one it lets every request pass, as the stage does until the
        trap file exists.
        """
        settings = self._context.settings
        file = settings.get("honeypot.file")

        if not isinstance(file, str) or file.strip() == "":
            return _NoTraps()

        return HoneypotRule(
            TrapFile(file),
            _ban_seconds(settings.nullable_integer("honeypot.ban_seconds", 86400)),
            self._checked_crawlers(crawlers_checked),
            settings.boolean("honeypot.ban_cross_site", False),
        )

    def probe_rule(self, crawlers_checked: bool) -> ProbeRule:
        settings = self._context.settings

        return ProbeRule(
            self.probe_catalogue(),
            _ban_seconds(settings.nullable_integer("probes.ban_seconds", 86400)),
            settings.integer("probes.ban_after", 3),
            settings.integer("probes.ban_window", 600),
            self._checked_crawlers(crawlers_checked),
            settings.boolean("probes.ban_cross_site", False),
            self._context.routes,
        )

    def probe_catalogue(self) -> ProbeCatalogue:
        """The administrator's own patterns first, then the groups switched on, and the exceptions.

        Raises InvalidProbePattern when a pattern does not fit.
        """
        settings = self._context.settings
        off = set(self.off_probe_groups())
        groups: dict[str, list[str]] = {
            ProbeCatalogue.CUSTOM: settings.strings("probes.patterns"),
            **{name: list(patterns) for name, patterns in self.probe_groups().items()},
        }

        return ProbeCatalogue(
            {name: patterns for name, patterns in groups.items() if name not in off},
            settings.strings("probes.exceptions"),
        )

    def probe_groups(self) -> dict[str, list[str]]:
        """Every group the stage may check, switched off or not, by name.

        ``probes.catalogue`` (``DefaultCatalogue.GROUPS`` unless the
        configuration replaces it), then ``probes.extra``, whose group of a
        name the catalogue has adds its patterns to that group. ValueError
        when either does not map group names to lists of patterns.
        """
        settings = self._context.settings
        groups: dict[str, list[str]] = {}

        for key in ("catalogue", "extra"):
            full = f"probes.{key}"
            section = (
                settings.section(full)
                if settings.get(full) is not None
                else (dict(DefaultCatalogue.GROUPS) if key == "catalogue" else {})
            )

            for name, patterns in section.items():
                if (
                    ProbeCatalogue.GROUP_NAME.fullmatch(name) is None
                    or name == ProbeCatalogue.CUSTOM
                ):
                    msg = (
                        f"{full} must map group names (lower case letters, digits and "
                        f'"_", starting with a letter; not "{ProbeCatalogue.CUSTOM}") to lists '
                        f'of patterns, "{name}" given.'
                    )
                    raise ValueError(msg)

                if not isinstance(patterns, list | tuple) or not all(
                    isinstance(pattern, str) for pattern in patterns
                ):
                    msg = f"{full}.{name} must be a list of strings."
                    raise ValueError(msg)

                groups[name] = [*groups.get(name, []), *patterns]

        return groups

    def off_probe_groups(self) -> list[str]:
        """The groups switched off: ``DefaultCatalogue.OFF`` less ``probes.enabled_groups``.

        And ``probes.disabled_groups``. Both hold the administrator's
        changes from the defaults, so a group a release adds is on.
        """
        settings = self._context.settings
        enabled = set(settings.strings("probes.enabled_groups"))
        off = [name for name in DefaultCatalogue.OFF if name not in enabled]

        return list(dict.fromkeys([*off, *settings.strings("probes.disabled_groups")]))

    def user_agent_rule(self) -> UserAgentRule:
        settings = self._context.settings

        return UserAgentRule(
            settings.strings("rules.user_agent.deny"),
            settings.boolean("rules.user_agent.deny_empty", False),
        )

    def header_rule(self) -> HeaderRule:
        settings = self._context.settings
        deny: dict[object, str | list[object]] = {}

        for name, fragments in settings.section("rules.header.deny").items():
            # One fragment may be given as a plain string, as HeaderRule takes it.
            deny[name] = (
                fragments
                if isinstance(fragments, str)
                else _list(f"rules.header.deny.{name}", fragments, "a string or a list of strings")
            )

        return HeaderRule(deny, settings.strings("rules.header.require"))

    def rdns_rule(self) -> RdnsRule:
        settings = self._context.settings

        return RdnsRule(
            self._context.resolver,
            settings.strings("rules.rdns.deny"),
            settings.boolean("rules.rdns.require_hostname", False),
            settings.boolean("rules.rdns.require_forward_match", False),
        )

    def frequency_filter(self) -> FrequencyFilter:
        settings = self._context.settings
        prefix = "filters.frequency"

        return FrequencyFilter(
            self._context.counters,
            self._context.clock,
            per_second=settings.nullable_integer(f"{prefix}.per_second"),
            per_minute=settings.nullable_integer(f"{prefix}.per_minute"),
            per_hour=settings.nullable_integer(f"{prefix}.per_hour"),
            per_day=settings.nullable_integer(f"{prefix}.per_day"),
            ipv6_prefix=self._ipv6_prefix(),
        )

    def cookie_filter(self) -> CookieFilter:
        settings = self._context.settings
        prefix = "filters.cookie"

        return CookieFilter(
            self._context.counters,
            self._context.clock,
            name=_string(f"{prefix}.name", settings.get(f"{prefix}.name", "ssjd")),
            value=_string(f"{prefix}.value", settings.get(f"{prefix}.value", "1")),
            limit=settings.integer(f"{prefix}.limit", 5),
            window=settings.integer(f"{prefix}.window", 3600),
            ipv6_prefix=self._ipv6_prefix(),
        )

    def referer_filter(self) -> RefererFilter:
        settings = self._context.settings

        return RefererFilter(
            self._context.counters,
            self._context.clock,
            limit=settings.integer("filters.referer.limit", 10),
            window=settings.integer("filters.referer.window", 3600),
            ipv6_prefix=self._ipv6_prefix(),
        )

    def multi_session_filter(self) -> MultiSessionFilter:
        settings = self._context.settings

        return MultiSessionFilter(
            self._context.counters,
            limit=settings.integer("filters.multi_session.limit", 5),
            window=settings.integer("filters.multi_session.window", 3600),
            ipv6_prefix=self._ipv6_prefix(),
        )

    def session_limit_filter(self) -> SessionLimitFilter:
        settings = self._context.settings

        return SessionLimitFilter(
            self._context.counters,
            limit=settings.integer("filters.session_limit.limit", 1000),
            period=settings.integer("filters.session_limit.period", 300),
            ipv6_prefix=self._ipv6_prefix(),
        )

    def trusted_bots(self) -> list[TrustedBot]:
        """The crawlers of ``rules.trusted_bots``: the defaults unless switched off, and the app's.

        ``rules.trusted_bots.bots`` maps a name to its ``user_agents`` and
        ``domains``. ValueError when it does not.
        """
        settings = self._context.settings
        bots = (
            TrustedBot.defaults() if settings.boolean("rules.trusted_bots.defaults", True) else []
        )

        for name, definition in settings.section("rules.trusted_bots.bots").items():
            key = f"rules.trusted_bots.bots.{name}"

            if not isinstance(definition, dict):
                msg = f'Setting "{key}" must map user_agents and domains to lists of strings.'
                raise ValueError(msg)

            bots.append(
                TrustedBot(
                    name,
                    _list(f"{key}.user_agents", definition.get("user_agents"), "a list of strings"),
                    _list(f"{key}.domains", definition.get("domains"), "a list of strings"),
                )
            )

        return bots

    def _checked_crawlers(self, crawlers_checked: bool) -> list[TrustedBot]:
        """The crawlers a client may claim to be for a short ban only.

        Those of the trusted crawlers' stage when it runs before and denies
        impostors; none otherwise, or anyone could claim a crawler's name.
        """
        deny = self._context.settings.boolean("rules.trusted_bots.deny_impostors", True)

        return self.trusted_bots() if crawlers_checked and deny else []

    def _ipv6_prefix(self) -> int:
        return self._context.settings.integer("ipv6_prefix", 64)


@final
class _NoTraps:
    """The honeypot of a site with no trap file: it lets every request pass."""

    def inspect(self, visitor: Visitor) -> Verdict | None:
        return None


def crawlers_checked_before(layout: PipelineLayout, id: str) -> bool:
    """Whether the trusted crawlers' stage runs, and before the stage ``id``.

    So a crawler reaching the honeypot or the probes unverified is one that
    stage could not check (PHP: ShieldonServiceProvider::crawlersCheckedBefore).
    """
    ids = layout.ids()

    return (
        layout.is_enabled(BuiltinStages.TRUSTED_BOTS)
        and id in ids
        and ids.index(BuiltinStages.TRUSTED_BOTS) < ids.index(id)
    )


def _ban_seconds(seconds: int | None) -> int | None:
    """0 or None bans for good, as the panel's empty field means."""
    return None if seconds is None or seconds == 0 else seconds


def _string(key: str, value: object) -> str:
    if not isinstance(value, str):
        msg = f'Setting "{key}" must be a string.'
        raise ValueError(msg)

    return value


def _list(key: str, value: object, expected: str) -> list[object]:
    if not isinstance(value, list):
        msg = f'Setting "{key}" must be {expected}.'
        raise ValueError(msg)

    return value
