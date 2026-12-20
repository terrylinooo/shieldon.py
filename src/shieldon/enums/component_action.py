"""What a component built in the panel does with a request that matches it."""

from enum import StrEnum

from shieldon.enums.action import Action


class ComponentAction(StrEnum):
    """What a component built in the panel does with a request that matches it.

    ALLOW lets it through, skipping every later stage; DENY refuses it;
    CHALLENGE shows the CAPTCHA (and bans the address for a while, as any
    challenge does).
    """

    ALLOW = "allow"
    DENY = "deny"
    CHALLENGE = "challenge"

    def verdict(self) -> Action:
        match self:
            case ComponentAction.ALLOW:
                return Action.ALLOW
            case ComponentAction.DENY:
                return Action.DENY
            case ComponentAction.CHALLENGE:
                return Action.CHALLENGE
