"""Who an admin panel audit entry names."""

from enum import StrEnum


class AuditActorType(StrEnum):
    """Who an admin panel audit entry names (the contract's ``AuditActor.type``)."""

    ACCOUNT = "account"
    APP_USER = "app_user"
    API_KEY = "api_key"
    CONSOLE = "console"
    GUEST = "guest"
