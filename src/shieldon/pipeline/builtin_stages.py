"""Shieldon's own stages, in the order they make sense in."""

from typing import ClassVar, final

from shieldon.inspection.described_stage import DescribedStage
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
from shieldon.inspection.rules.trusted_bot_rule import TrustedBotRule
from shieldon.inspection.rules.user_agent_rule import UserAgentRule


@final
class BuiltinStages:
    """Shieldon's own stages, in the order they make sense in.

    The rules that allow first, then the honeypot and the scanner probes
    (which ban, so they wait for every stage that allows), the cheap rules
    that deny, the DNS rule, and the filters. A built-in stage the
    configuration leaves out is still offered on the Rule components page,
    switched off, at its place in this order.
    """

    CLASSES: ClassVar[tuple[type[DescribedStage], ...]] = (
        IpRule,
        RuleListRule,
        TrustedBotRule,
        HoneypotRule,
        ProbeRule,
        UserAgentRule,
        HeaderRule,
        RdnsRule,
        FrequencyFilter,
        CookieFilter,
        RefererFilter,
        MultiSessionFilter,
        SessionLimitFilter,
    )

    # The ids the order judge knows by name.
    IP: ClassVar[str] = "ip"
    RULE_LIST: ClassVar[str] = "rule_list"
    TRUSTED_BOTS: ClassVar[str] = "trusted_bots"
    HONEYPOT: ClassVar[str] = "honeypot"
    PROBES: ClassVar[str] = "probes"
    FREQUENCY: ClassVar[str] = "frequency"
    SESSION_LIMIT: ClassVar[str] = "session_limit"

    @classmethod
    def is_builtin(cls, stage_class: object) -> bool:
        """Whether ``stage_class`` is one of CLASSES (the class itself, not a subclass)."""
        return any(stage_class is builtin for builtin in cls.CLASSES)
