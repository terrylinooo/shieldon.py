"""The parts of Shieldon a person or a key may be allowed to use."""

from enum import StrEnum

from shieldon.enums.access_action import AccessAction


class AccessResource(StrEnum):
    """The parts of Shieldon a person or a key may be allowed to use.

    The rows of the permission matrix. Each takes the actions ``actions()``
    lists; "resource:action" (rules:create) is the permission string.
    """

    DASHBOARD = "dashboard"
    RULES = "rules"
    LOGS = "logs"
    # The edge status, blocklists and ranges.
    EDGE = "edge"
    # The edge firewalls' credentials: written, never read back ("set" or "not set").
    EDGE_CREDENTIALS = "edge_credentials"
    SETTINGS = "settings"
    # The inspection pipeline: the order and switches of its stages (update),
    # and the components built in the panel (create, update, delete). A
    # stage's options stay settings:update.
    COMPONENTS = "components"
    # The panel's own accounts; only Owners ever manage them.
    USERS = "users"
    API_KEYS = "api_keys"
    AUDIT = "audit"
    # What an AI agent's key asked to change and a person must approve first
    # (approve and reject are updates).
    APPROVALS = "approvals"
    # How the install is set up and whether it is healthy: versions, switches,
    # the doctor's checks (read only; secrets only "set").
    SYSTEM = "system"

    def actions(self) -> list[AccessAction]:
        match self:
            case AccessResource.DASHBOARD | AccessResource.AUDIT | AccessResource.SYSTEM:
                return [AccessAction.VIEW]
            case (
                AccessResource.RULES
                | AccessResource.COMPONENTS
                | AccessResource.USERS
                | AccessResource.API_KEYS
            ):
                return [
                    AccessAction.VIEW,
                    AccessAction.CREATE,
                    AccessAction.UPDATE,
                    AccessAction.DELETE,
                ]
            case AccessResource.LOGS:
                return [AccessAction.VIEW, AccessAction.EXPORT]
            case AccessResource.EDGE:
                return [
                    AccessAction.VIEW,
                    AccessAction.CREATE,
                    AccessAction.UPDATE,
                    AccessAction.DELETE,
                    AccessAction.SYNC,
                    AccessAction.TEST,
                ]
            case (
                AccessResource.EDGE_CREDENTIALS | AccessResource.SETTINGS | AccessResource.APPROVALS
            ):
                return [AccessAction.VIEW, AccessAction.UPDATE]

    def permission(self, action: AccessAction) -> str:
        return f"{self.value}:{action.value}"
