"""What an admin panel audit entry records."""

from enum import StrEnum


class AuditEvent(StrEnum):
    """What an admin panel audit entry records: "<resource>.<what happened>".

    The contract's ``AuditEvent`` (PHP: Laravel\\Enums\\AuditEvent). The
    resource is a row of the permission matrix, or "session" and
    "account" for signing in and a person's own password and second
    factor. Stage P1b records the sign-in's and the account's; the others
    come with their operations.
    """

    LOGIN = "session.login"
    LOGIN_FAILED = "session.login_failed"
    TWO_FACTOR_FAILED = "session.two_factor_failed"
    CONFIRMED = "session.confirm"
    CONFIRM_FAILED = "session.confirm_failed"
    LOGOUT = "session.logout"

    PASSWORD_CHANGED = "account.password"  # noqa: S105 -- an event's name
    TWO_FACTOR_ENABLED = "account.two_factor_enabled"
    TWO_FACTOR_SETUP_FAILED = "account.two_factor_setup_failed"
    TWO_FACTOR_DISABLED = "account.two_factor_disabled"
    RECOVERY_CODES_REGENERATED = "account.recovery_codes"

    USER_CREATED = "users.create"
    USER_UPDATED = "users.update"
    USER_PASSWORD_SET = "users.password"  # noqa: S105 -- an event's name
    USER_TWO_FACTOR_RESET = "users.two_factor_reset"
    USER_DELETED = "users.delete"
    TWO_FACTOR_POLICY_CHANGED = "users.two_factor_policy"

    API_KEY_CREATED = "api_keys.create"
    API_KEY_REVOKED = "api_keys.delete"
    API_KEY_REFUSED = "api_keys.refused"

    APPROVAL_REQUESTED = "approvals.request"
    APPROVAL_APPROVED = "approvals.approve"
    APPROVAL_REJECTED = "approvals.reject"
    APPROVAL_FAILED = "approvals.approve_failed"

    RULE_CREATED = "rules.create"
    RULE_UPDATED = "rules.update"
    RULE_DELETED = "rules.delete"
    BAN_REFUSED = "rules.ban_refused"

    COMPONENT_CREATED = "components.create"
    COMPONENT_UPDATED = "components.update"
    COMPONENT_DELETED = "components.delete"
    PIPELINE_ARRANGED = "components.arrange"
    PIPELINE_RESET = "components.reset"

    SETTINGS_UPDATED = "settings.update"
    LOGO_UPDATED = "settings.logo_update"
    LOGO_DELETED = "settings.logo_delete"

    CREDENTIALS_UPDATED = "edge_credentials.update"

    EDGE_SYNC = "edge.sync"
    BLOCKLIST_ADDED = "edge.blocklist_add"
    BLOCKLIST_REMOVED = "edge.blocklist_remove"
    RANGES_ADDED = "edge.ranges_add"
    RANGES_REMOVED = "edge.ranges_remove"
    RANGES_RESET = "edge.ranges_reset"
    RANGES_REFRESHED = "edge.ranges_refresh"

    def resource(self) -> str:
        """The part before the dot: what the entry is about."""
        return self.value.split(".", 1)[0]
