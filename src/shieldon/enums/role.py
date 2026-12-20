"""A preset that ticks the permission matrix."""

from enum import StrEnum

from shieldon.access.permissions import Permissions
from shieldon.enums.access_action import AccessAction
from shieldon.enums.access_resource import AccessResource


class Role(StrEnum):
    """A preset that ticks the permission matrix.

    Every box stays editable per account, except that an Owner holds every
    permission and only an Owner holds the users:* ones (only Owners manage
    accounts).
    """

    OWNER = "owner"
    ADMIN = "admin"
    OPERATOR = "operator"
    VIEWER = "viewer"

    def preset(self) -> Permissions:
        """The permissions the preset ticks."""

        def view(*resources: AccessResource) -> list[str]:
            return [resource.permission(AccessAction.VIEW) for resource in resources]

        match self:
            case Role.OWNER:
                return Permissions.all()
            case Role.ADMIN:
                return Permissions.all().without(AccessResource.USERS)
            case Role.OPERATOR:
                return Permissions.of(
                    [
                        *view(
                            AccessResource.DASHBOARD,
                            AccessResource.LOGS,
                            AccessResource.EDGE_CREDENTIALS,
                            AccessResource.SETTINGS,
                            AccessResource.COMPONENTS,
                            AccessResource.API_KEYS,
                        ),
                        "rules:create",
                        "rules:update",
                        "rules:delete",
                        "rules:view",
                        "logs:export",
                        "edge:view",
                        "edge:create",
                        "edge:update",
                        "edge:delete",
                        "edge:sync",
                        "edge:test",
                        "api_keys:create",
                        "api_keys:delete",
                        "approvals:view",
                        "approvals:update",
                    ]
                )
            case Role.VIEWER:
                return Permissions.of(
                    view(
                        AccessResource.DASHBOARD,
                        AccessResource.RULES,
                        AccessResource.LOGS,
                        AccessResource.EDGE,
                        AccessResource.EDGE_CREDENTIALS,
                        AccessResource.SETTINGS,
                        AccessResource.COMPONENTS,
                        AccessResource.APPROVALS,
                    )
                )

    def grant(self, chosen: Permissions | None = None) -> Permissions:
        """What an account of this role holds when ``chosen`` is ticked.

        Every permission for an Owner; ``chosen`` (the preset when None)
        without the Owners' own users:* for the others.
        """
        if self is Role.OWNER:
            return Permissions.all()
        return (chosen if chosen is not None else self.preset()).without(AccessResource.USERS)
