"""The stages checked in memory, built from the settings in force, for the panel's tester."""

from collections.abc import Callable
from typing import final

from shieldon.components.component_stage import ComponentStage
from shieldon.contracts.app_routes import AppRoutes
from shieldon.honeypot.trap_file import TrapFile
from shieldon.inspection.rules.header_rule import HeaderRule
from shieldon.inspection.rules.honeypot_rule import HoneypotRule
from shieldon.inspection.rules.ip_rule import IpRule
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.inspection.rules.trusted_bot import TrustedBot
from shieldon.inspection.rules.user_agent_rule import UserAgentRule
from shieldon.inspection.stage import Stage
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.pipeline.builtin_stages import BuiltinStages
from shieldon.pipeline.pipeline_entry import PipelineEntry
from shieldon.pipeline.pipeline_layout import PipelineLayout
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.settings.settings import Settings


@final
class StageFactory:
    """The stages checked in memory, built from the settings (PHP: Inspection\\StageFactory).

    What the Rule components page's tester runs (``PipelineTrial``): the IP
    rule, the honeypot, the scanner probes, the user agent and header
    rules, the components, and an app's stage that says it is checked in
    memory, built by ``build_app_stage`` (its class called with no
    argument by default). Each reads the request alone and keeps nothing.
    The probe groups are read here for the probes' card too.
    """

    __slots__ = ("_build_app_stage", "_routes", "_settings")

    def __init__(
        self,
        settings: Settings,
        routes: AppRoutes | None = None,
        build_app_stage: Callable[[type], Stage] | None = None,
    ) -> None:
        self._settings = settings
        self._routes = routes
        self._build_app_stage = build_app_stage

    def build(self, entry: PipelineEntry, layout: PipelineLayout) -> Stage:
        """The stage of a pipeline entry the tester runs.

        ValueError for a built-in stage that is not checked in memory, which
        the tester never runs.
        """
        if entry.component is not None:
            return ComponentStage(entry.component)

        stage = entry.stage_class

        if stage is None:
            msg = f"{entry.id()} is neither a component nor a stage class."
            raise ValueError(msg)

        builders: dict[type, Callable[[], Stage]] = {
            IpRule: self.ip_rule,
            HoneypotRule: lambda: self.honeypot_rule(_crawlers_before(layout, entry.id())),
            ProbeRule: lambda: self.probe_rule(_crawlers_before(layout, entry.id())),
            UserAgentRule: self.user_agent_rule,
            HeaderRule: self.header_rule,
        }

        if stage in builders:
            return builders[stage]()

        if BuiltinStages.is_builtin(stage):
            msg = f"{entry.id()} is not checked in memory."
            raise ValueError(msg)

        built: Stage = stage() if self._build_app_stage is None else self._build_app_stage(stage)

        return built

    def ip_rule(self) -> IpRule:
        settings = self._settings

        return IpRule(
            settings.strings("rules.ip.allow"),
            settings.strings("rules.ip.deny"),
            settings.boolean("rules.ip.deny_all", False),
        )

    def honeypot_rule(self, crawlers_checked: bool) -> Stage:
        """The honeypot, its traps the file ``honeypot.file`` names.

        Without one it does nothing, as the stage does until the trap file
        exists.
        """
        settings = self._settings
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
        settings = self._settings

        return ProbeRule(
            self.probe_catalogue(),
            _ban_seconds(settings.nullable_integer("probes.ban_seconds", 86400)),
            settings.integer("probes.ban_after", 3),
            settings.integer("probes.ban_window", 600),
            self._checked_crawlers(crawlers_checked),
            settings.boolean("probes.ban_cross_site", False),
            self._routes,
        )

    def probe_catalogue(self) -> ProbeCatalogue:
        """The administrator's own patterns first, then the groups switched on, and the exceptions.

        Raises InvalidProbePattern when a pattern does not fit.
        """
        off = set(self.off_probe_groups())
        groups: dict[str, list[str]] = {
            ProbeCatalogue.CUSTOM: self._settings.strings("probes.patterns"),
            **{name: list(patterns) for name, patterns in self.probe_groups().items()},
        }

        return ProbeCatalogue(
            {name: patterns for name, patterns in groups.items() if name not in off},
            self._settings.strings("probes.exceptions"),
        )

    def probe_groups(self) -> dict[str, list[str]]:
        """Every group the stage may check, switched off or not, by name.

        ``probes.catalogue`` (``DefaultCatalogue.GROUPS`` unless the
        configuration replaces it), then ``probes.extra``, whose group of a
        name the catalogue has adds its patterns to that group. ValueError
        when either does not map group names to lists of patterns.
        """
        groups: dict[str, list[str]] = {}

        for key in ("catalogue", "extra"):
            full = f"probes.{key}"
            section = (
                self._settings.section(full)
                if self._settings.get(full) is not None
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
        enabled = set(self._settings.strings("probes.enabled_groups"))
        off = [name for name in DefaultCatalogue.OFF if name not in enabled]

        return list(dict.fromkeys([*off, *self._settings.strings("probes.disabled_groups")]))

    def user_agent_rule(self) -> UserAgentRule:
        return UserAgentRule(
            self._settings.strings("rules.user_agent.deny"),
            self._settings.boolean("rules.user_agent.deny_empty", False),
        )

    def header_rule(self) -> HeaderRule:
        deny: dict[object, str | list[object]] = {}

        for name, fragments in self._settings.section("rules.header.deny").items():
            # One fragment may be given as a plain string, as HeaderRule takes it.
            deny[name] = (
                fragments if isinstance(fragments, str) else list(_strings(name, fragments))
            )

        return HeaderRule(deny, self._settings.strings("rules.header.require"))

    def _checked_crawlers(self, crawlers_checked: bool) -> list[TrustedBot]:
        """The crawlers a client may claim to be for a short ban only.

        Those of the trusted crawlers' stage when it runs before and denies
        impostors; none otherwise, or anyone could claim a crawler's name.
        """
        deny = self._settings.boolean("rules.trusted_bots.deny_impostors", True)

        return TrustedBot.defaults() if crawlers_checked and deny else []


@final
class _NoTraps:
    """The honeypot of a site with no trap file: it lets every request pass."""

    def inspect(self, visitor: Visitor) -> Verdict | None:
        return None


def _crawlers_before(layout: PipelineLayout, id: str) -> bool:
    """Whether the trusted crawlers' stage runs, and before the stage ``id``."""
    ids = layout.ids()

    return (
        layout.is_enabled(BuiltinStages.TRUSTED_BOTS)
        and BuiltinStages.TRUSTED_BOTS in ids
        and ids.index(BuiltinStages.TRUSTED_BOTS) < ids.index(id)
    )


def _ban_seconds(seconds: int | None) -> int | None:
    """0 or None bans for good, as the panel's empty field means."""
    return None if seconds is None or seconds == 0 else seconds


def _strings(name: str, fragments: object) -> list[object]:
    if not isinstance(fragments, list):
        msg = f"rules.header.deny.{name} must be a string or a list of strings."
        raise ValueError(msg)

    return fragments
