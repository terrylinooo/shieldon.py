"""What the order judge finds wrong with an order of the inspection pipeline."""

from enum import StrEnum

from shieldon.enums.finding_severity import FindingSeverity


class OrderProblem(StrEnum):
    """What the order judge (OrderJudge) finds wrong with an order of the pipeline.

    A finding names the stage it is about and, when another stage causes
    it, that one ("other").
    """

    # One of Shieldon's stages that allow (the IP rule, the stored rules, the
    # trusted crawlers) runs after a filter: the visitors it would let through
    # are counted first, and challenged or queued when they go over a limit.
    # An allowed IP or a verified crawler must skip the filters. Error.
    ALLOW_AFTER_FILTER = "allow_after_filter"
    # A component or an app stage that allows runs after a filter: the
    # visitors it lets through are counted first. That can be meant ("count
    # everyone, then let /api/* past the cookie check"), so it is a warning.
    CUSTOM_ALLOW_AFTER_FILTER = "custom_allow_after_filter"
    # The stored rules (RuleListRule) run after a stage that denies or
    # challenges, other than the IP rule: an address an administrator allowed
    # can still be blocked. Only the IP rule may come first. Error.
    MANUAL_RULES_SHADOWED = "manual_rules_shadowed"
    # One of Shieldon's stages that allow, other than the IP rule (the trusted
    # crawlers), runs before the stored rules: the visitors it lets in skip
    # the manual bans and the temporary bans. Error.
    BANS_SKIPPED = "bans_skipped"
    # A component or an app stage that allows runs before the stored rules:
    # the visitors it lets in skip the manual bans and the temporary bans.
    # Warning.
    CUSTOM_BANS_SKIPPED = "custom_bans_skipped"
    # The IP rule runs after a stage that denies or challenges, other than the
    # stored rules: its allow list no longer wins. Error.
    ALLOW_LIST_SHADOWED = "allow_list_shadowed"
    # The stored rules run before the IP rule: a temporary ban (or a manual
    # one) wins over the IP rule's allow list. Warning.
    BANS_OVER_ALLOW_LIST = "bans_over_allow_list"
    # A component or an app stage that allows runs before the IP rule: the
    # visitors it lets in skip the IP rule's deny list. Warning.
    CUSTOM_ALLOW_BEFORE_IP = "custom_allow_before_ip"
    # A stage that denies or challenges, other than the IP rule and the stored
    # rules (a header, user agent or reverse DNS rule, a component), runs
    # before the trusted crawlers: a real search engine it matches is blocked
    # before it is verified. Warning.
    CRAWLERS_BLOCKED = "crawlers_blocked"
    # A stage that asks for bans (StageDescription.bans, such as the
    # honeypot) runs before a stage that can allow other than the IP rule and
    # the stored rules (which have errors of their own): the trusted crawlers,
    # a component or an app stage. A visitor that stage would let in is
    # banned instead, as by the honeypot when it requests a decoy URL.
    # Warning.
    BAN_BEFORE_ALLOW = "ban_before_allow"
    # A stage that denies or challenges, not a filter, runs after a filter:
    # every visitor it would block is counted first, and may be challenged or
    # banned by the filter instead. Warning.
    DENY_AFTER_FILTER = "deny_after_filter"
    # A dear stage (DNS lookups) runs before a cheaper one that denies: the
    # visitors the cheaper stage would deny cost a lookup first. Warning.
    COSTLY_BEFORE_CHEAP = "costly_before_cheap"
    # The online limit runs without the frequency filter in front of it: a bot
    # that drops its session cookie takes a seat per request and can queue
    # everyone else. Warning.
    SESSION_LIMIT_UNGUARDED = "session_limit_unguarded"
    # The stored rules are switched off while temporary bans are on: bans are
    # stored, and nothing acts on them, nor on manual allows and bans.
    # Warning.
    STORED_RULES_OFF = "stored_rules_off"
    # Every stage is switched off: every visitor is let through. Warning.
    NOTHING_ENABLED = "nothing_enabled"

    def severity(self) -> FindingSeverity:
        if self in _ERRORS:
            return FindingSeverity.ERROR
        return FindingSeverity.WARNING

    def needs_confirmation(self) -> bool:
        """Whether saving an order with this finding needs a recent password confirmation.

        True when it loosens the firewall that much: nothing runs, nothing
        acts on the bans, or a component or an app stage lets visitors past
        the bans (which a spoofed user agent or header can claim) or past the
        IP deny list.
        """
        return self in _NEEDS_CONFIRMATION


_ERRORS = frozenset(
    {
        OrderProblem.ALLOW_AFTER_FILTER,
        OrderProblem.MANUAL_RULES_SHADOWED,
        OrderProblem.BANS_SKIPPED,
        OrderProblem.ALLOW_LIST_SHADOWED,
    }
)

_NEEDS_CONFIRMATION = frozenset(
    {
        OrderProblem.CUSTOM_BANS_SKIPPED,
        OrderProblem.CUSTOM_ALLOW_BEFORE_IP,
        OrderProblem.STORED_RULES_OFF,
        OrderProblem.NOTHING_ENABLED,
    }
)
