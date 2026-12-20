"""Which settings may be edited at run time, and what each accepts."""

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from types import MappingProxyType
from typing import Final, Self, final

from shieldon.actions.ban_ip import BanIp
from shieldon.actions.prune_expired import PruneExpired
from shieldon.enums.setting_type import SettingType
from shieldon.inspection.ban_request import BanRequest
from shieldon.inspection.stage_description import StageDescription
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.probes.probe_pattern import ProbePattern
from shieldon.settings.invalid_setting import InvalidSetting
from shieldon.settings.setting import Setting


def _whole(pattern: re.Pattern[str]) -> re.Pattern[str]:
    """A pattern written for ``fullmatch()``, anchored for ``Setting``'s search."""
    return re.compile(rf"\A(?:{pattern.pattern})\Z", pattern.flags)


# PCRE's \S without the u flag: anything but ASCII white space.
_NON_BLANK: Final = re.compile(r"[^\t\n\x0b\f\r ]")
_HEADER: Final = re.compile(r"\A[A-Za-z0-9-]{1,64}\Z")
_DRIVER: Final = re.compile(r"\A[a-z][a-z0-9_]{0,31}\Z")
_GROUP: Final = _whole(ProbeCatalogue.GROUP_NAME)
_PROBE: Final = _whole(ProbePattern.SYNTAX)
_STAGE_ID: Final = _whole(StageDescription.ANY_ID)

_T = SettingType


@final
class SettingsSchema:
    """Which settings may be edited at run time, and what each accepts.

    Edited settings are stored in a SettingsRepository, for example from an
    admin panel. Keys follow the layout of the static configuration, so a
    stored value replaces the static one under the same key. Anything that
    names a class, a connection, a file or a route stays static on purpose:
    a panel must not be able to load code or move data. The edge firewalls'
    credentials are the one kind of credential that may be stored
    (``SettingType.SECRET``), sealed, so an administrator can set up an edge
    without a deploy. Apps can add their own settings with ``with_settings()``.
    """

    # The fields of each built-in edge provider, under
    # edge.providers.<provider>.<field>, as EdgeProviders.from_settings()
    # reads them (<provider>_<field>).
    EDGE_PROVIDERS: Final[Mapping[str, Mapping[str, SettingType]]] = MappingProxyType(
        {
            "cloudflare": MappingProxyType(
                {
                    "api_token": _T.SECRET,
                    "account_id": _T.NULLABLE_STRING,
                    "list_id": _T.NULLABLE_STRING,
                }
            ),
            "aws": MappingProxyType(
                {
                    "access_key_id": _T.NULLABLE_STRING,
                    "secret_access_key": _T.SECRET,
                    "session_token": _T.SECRET,
                    "region": _T.NULLABLE_STRING,
                    "scope": _T.NULLABLE_STRING,
                    "ipv4_set_name": _T.NULLABLE_STRING,
                    "ipv4_set_id": _T.NULLABLE_STRING,
                    "ipv6_set_name": _T.NULLABLE_STRING,
                    "ipv6_set_id": _T.NULLABLE_STRING,
                }
            ),
            "google": MappingProxyType(
                {
                    "credentials": _T.SECRET,
                    "project_id": _T.NULLABLE_STRING,
                    "location": _T.NULLABLE_STRING,
                    "ipv4_group": _T.NULLABLE_STRING,
                    "ipv6_group": _T.NULLABLE_STRING,
                }
            ),
            "azure": MappingProxyType(
                {
                    "tenant_id": _T.NULLABLE_STRING,
                    "client_id": _T.NULLABLE_STRING,
                    "client_secret": _T.SECRET,
                    "subscription_id": _T.NULLABLE_STRING,
                    "resource_group": _T.NULLABLE_STRING,
                    "policy_name": _T.NULLABLE_STRING,
                    "policy_type": _T.NULLABLE_STRING,
                    "match_variable": _T.NULLABLE_STRING,
                    "ipv6": _T.BOOL,
                }
            ),
        }
    )

    # The most bans pushed to one provider that may be set.
    MAX_EDGE_ENTRIES: Final = 1_000_000

    __slots__ = ("_ordered", "_settings")

    def __init__(
        self, settings: Iterable[Setting], ordered: Sequence[tuple[str, str]] = ()
    ) -> None:
        """``ordered``: pairs of integer keys where the first must not exceed the second."""
        by_key = {setting.key: setting for setting in settings}
        self._settings: Mapping[str, Setting] = MappingProxyType(dict(sorted(by_key.items())))
        self._ordered = tuple(ordered)

    @classmethod
    def defaults(cls) -> Self:
        """The settings Shieldon's own stages, pages and listeners read."""

        def positive(key: str) -> Setting:
            return Setting(key, _T.INT, min=1)

        def limit(key: str) -> Setting:
            return Setting(key, _T.NULLABLE_INT, min=1)

        def boolean(key: str) -> Setting:
            return Setting(key, _T.BOOL)

        def fragments(key: str) -> Setting:
            return Setting(key, _T.STRINGS, pattern=_NON_BLANK)

        return cls(
            [
                Setting("rules.ip.allow", _T.IP_RANGES),
                Setting("rules.ip.deny", _T.IP_RANGES),
                boolean("rules.ip.deny_all"),
                boolean("rules.trusted_bots.deny_impostors"),
                fragments("rules.user_agent.deny"),
                boolean("rules.user_agent.deny_empty"),
                Setting("rules.header.require", _T.STRINGS, pattern=_HEADER),
                fragments("rules.rdns.deny"),
                boolean("rules.rdns.require_hostname"),
                boolean("rules.rdns.require_forward_match"),
                limit("filters.frequency.per_second"),
                limit("filters.frequency.per_minute"),
                limit("filters.frequency.per_hour"),
                limit("filters.frequency.per_day"),
                positive("filters.cookie.limit"),
                positive("filters.cookie.window"),
                positive("filters.referer.limit"),
                positive("filters.referer.window"),
                positive("filters.multi_session.limit"),
                positive("filters.multi_session.window"),
                positive("filters.session_limit.limit"),
                positive("filters.session_limit.period"),
                # How long a client that requests a decoy URL is banned; None or 0 for good.
                Setting("honeypot.ban_seconds", _T.NULLABLE_INT, min=0, max=BanIp.MAX_SECONDS),
                # Whether a browser's request made for another site bans too (Tripwire).
                boolean("honeypot.ban_cross_site"),
                # The scanner probes (ProbeRule): the changes from the
                # catalogue's defaults, groups on by default switched off and
                # groups of DefaultCatalogue.OFF switched on (a name the
                # catalogue lacks changes nothing, so taking a group out of
                # the configuration never breaks the settings; a group it
                # gains keeps its default), the administrator's own patterns
                # and exceptions, and the ban.
                Setting("probes.disabled_groups", _T.STRINGS, pattern=_GROUP),
                Setting("probes.enabled_groups", _T.STRINGS, pattern=_GROUP),
                Setting("probes.patterns", _T.STRINGS, pattern=_PROBE),
                Setting("probes.exceptions", _T.STRINGS, pattern=_PROBE),
                Setting("probes.ban_seconds", _T.NULLABLE_INT, min=0, max=BanIp.MAX_SECONDS),
                Setting("probes.ban_after", _T.INT, min=1, max=BanRequest.MAX_AFTER),
                Setting("probes.ban_window", _T.INT, min=1, max=BanRequest.MAX_WITHIN),
                boolean("probes.ban_cross_site"),
                limit("bans.temporary_seconds"),
                boolean("bans.escalation.enabled"),
                positive("bans.escalation.attempts"),
                positive("bans.escalation.within"),
                positive("bans.escalation.reset_after"),
                Setting("captcha.driver", _T.STRING, pattern=_DRIVER),
                # Not checked here: the pages leave a bad link out and log it,
                # so a typo never turns them into an error page.
                Setting("pages.contact_url", _T.NULLABLE_STRING),
                boolean("pages.show_reason"),
                Setting(
                    "logs.retention_days", _T.NULLABLE_INT, min=1, max=PruneExpired.MAX_LOG_DAYS
                ),
                Setting(
                    "notifications.events",
                    _T.STRINGS,
                    choices=(
                        "ban_escalated",
                        "temporary_ban",
                        "manual_ban",
                        "honeypot_ban",
                        "probe_ban",
                        "stage_ban",
                    ),
                ),
                # Not limited to the built-in drivers: the edge setup reports
                # a name it does not know, so a typo never fails a request.
                Setting("edge.drivers", _T.NAMES),
                boolean("edge.dry_run"),
                Setting("edge.max_entries", _T.INT, min=1, max=cls.MAX_EDGE_ENTRIES),
                Setting("edge.never_block", _T.IP_RANGES),
                boolean("edge.skip_trusted_bots"),
                boolean("edge.sync_on_change"),
                # The pipeline's order and the stages switched on or off
                # against the configuration (PipelineLayout), stored by the
                # Rule components page. An id only picks among the stages the
                # configuration and the panel offer: none is loaded by its name.
                Setting("pipeline.order", _T.STRINGS, pattern=_STAGE_ID),
                Setting("pipeline.enabled", _T.STRINGS, pattern=_STAGE_ID),
                Setting("pipeline.disabled", _T.STRINGS, pattern=_STAGE_ID),
                *cls._edge_providers(),
            ],
            [("bans.escalation.within", "bans.escalation.reset_after")],
        )

    @classmethod
    def _edge_providers(cls) -> list[Setting]:
        """The fields of the edge providers.

        Their values are checked by the drivers when they are built, not
        here, so a value the drivers read loosely (a scope in lower case)
        keeps working.
        """
        return [
            Setting(f"edge.providers.{provider}.{name}", kind)
            for provider, fields in cls.EDGE_PROVIDERS.items()
            for name, kind in fields.items()
        ]

    def with_settings(self, *settings: Setting) -> "SettingsSchema":
        """This schema with more settings, replacing any with the same key."""
        return SettingsSchema([*self._settings.values(), *settings], self._ordered)

    def has(self, key: str) -> bool:
        return key in self._settings

    def setting(self, key: str) -> Setting:
        """The setting under ``key``.

        Raises InvalidSetting when the key is not an editable setting; it has
        no key, as there is no such setting.
        """
        try:
            return self._settings[key]
        except KeyError:
            msg = f'"{key}" is not a setting that can be changed at run time.'
            raise InvalidSetting(msg) from None

    def all(self) -> Mapping[str, Setting]:
        """Every setting, sorted by key."""
        return self._settings

    def assert_consistent(self, value: Callable[[str], object]) -> None:
        """Check the rules that span several settings.

        ``value`` reads the resolved value of a key. Raises InvalidSetting
        when a rule is broken, keyed by the lower setting.
        """
        for lower, upper in self._ordered:
            low = value(lower)
            high = value(upper)

            if type(low) is int and type(high) is int and low > high:
                msg = f'Setting "{lower}" must not be greater than "{upper}".'
                raise InvalidSetting(msg, lower)
