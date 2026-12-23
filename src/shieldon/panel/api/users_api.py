"""The Users page's changes: the panel's accounts and the two-factor policy, by Owners only."""

from typing import Final, final

from shieldon.access.permissions import Permissions
from shieldon.clock.timestamp import Timestamp
from shieldon.contracts.clock import Clock
from shieldon.enums.audit_event import AuditEvent
from shieldon.enums.role import Role
from shieldon.panel.accounts.account import Account
from shieldon.panel.accounts.account_error import AccountError
from shieldon.panel.accounts.accounts import Accounts
from shieldon.panel.api import answers
from shieldon.panel.api.validation import Invalid, body, items, validate
from shieldon.panel.audit.audit_record import AuditActor
from shieldon.panel.audit.auditor import Auditor
from shieldon.panel.auth.two_factor import TwoFactor
from shieldon.panel.auth.two_factor_policy import TwoFactorPolicy
from shieldon.panel.call import PanelCall
from shieldon.panel.response import PanelResponse

_ROLES: Final = ",".join(role.value for role in Role)


@final
class UsersApi:
    """``POST /api/users``, ``PUT``/``DELETE /api/users/{id}``, its password and second factor.

    PHP: UserController's store, update, password, resetTwoFactor,
    destroy and policy. Every route needs ``users:*`` and sudo mode (the
    route's guard); the last Owner cannot be demoted or deleted. A new
    password, and a deleted account, end the account's sessions. The
    audit log records each change, with the name, role and permissions
    before and after.
    """

    __slots__ = ("_accounts", "_audit", "_clock", "_policy", "_two_factor")

    def __init__(
        self,
        accounts: Accounts,
        two_factor: TwoFactor,
        policy: TwoFactorPolicy,
        clock: Clock,
        audit: Auditor,
    ) -> None:
        self._accounts = accounts
        self._two_factor = two_factor
        self._policy = policy
        self._clock = clock
        self._audit = audit

    def create(self, call: PanelCall) -> PanelResponse:
        data = body(call.request)
        values = validate(
            data,
            {
                "username": ("required", "string", "max:64"),
                "name": ("string",),
                "password": ("required", "string"),
                **_ACCESS,
            },
        )
        permissions = _permissions(data)

        try:
            account = self._accounts.create(
                str(values["username"]),
                str(values.get("name", "")),
                str(values["password"]),
                Role(str(values["role"])),
                permissions,
            )
        except AccountError as error:
            raise Invalid.one(error.field, str(error)) from error

        self._record(call, AuditEvent.USER_CREATED, account.username, after=_audited(account))

        return PanelResponse.json(201, {"data": answers.account(account)})

    def update(self, call: PanelCall) -> PanelResponse:
        account = self._find(call)

        if account is None:
            return answers.not_found()

        data = body(call.request)
        values = validate(data, {"name": ("string",), **_ACCESS})
        permissions = _permissions(data)

        try:
            updated = self._accounts.update(
                account, str(values.get("name", "")), Role(str(values["role"])), permissions
            )
        except AccountError as error:
            raise Invalid.one(error.field, str(error)) from error

        before, after = _audited(account), _audited(updated)

        # Saved without a change: nothing for the log.
        if before != after:
            self._record(
                call, AuditEvent.USER_UPDATED, updated.username, before=before, after=after
            )

        return PanelResponse.json(200, {"data": answers.account(updated)})

    def set_password(self, call: PanelCall) -> PanelResponse:
        """A new password for the account; its sessions end."""
        account = self._find(call)

        if account is None:
            return answers.not_found()

        values = validate(body(call.request), {"password": ("required", "string")})

        try:
            self._accounts.set_password(account, str(values["password"]))
        except AccountError as error:
            raise Invalid.one(error.field, str(error)) from error

        self._record(call, AuditEvent.USER_PASSWORD_SET, account.username)

        return PanelResponse(204)

    def reset_two_factor(self, call: PanelCall) -> PanelResponse:
        """The account's second factor cleared: for one that lost its phone and its codes."""
        account = self._find(call)

        if account is None:
            return answers.not_found()

        self._two_factor.disable(account)
        self._record(
            call,
            AuditEvent.USER_TWO_FACTOR_RESET,
            account.username,
            before={"two_factor": account.two_factor},
            after={"two_factor": False},
        )

        return PanelResponse(204)

    def delete(self, call: PanelCall) -> PanelResponse:
        account = self._find(call)

        if account is None:
            return answers.not_found()

        try:
            self._accounts.delete(account)
        except AccountError as error:
            raise Invalid.one(error.field, str(error)) from error

        self._record(call, AuditEvent.USER_DELETED, account.username, before=_audited(account))

        return PanelResponse(204)

    def update_policy(self, call: PanelCall) -> PanelResponse:
        """``PUT /api/users/two-factor-policy {roles}``: the roles that must use a second factor."""
        data = body(call.request)
        validate(data, {"roles": ("present", "array")})
        roles: list[Role] = []

        for index, item in enumerate(items(data["roles"])):
            name = f"roles.{index}"

            if not isinstance(item, str):
                raise Invalid.one(name, f"The {name} field must be a string.")

            if item not in Role:
                raise Invalid.one(name, f"The selected {name} is invalid.")

            roles.append(Role(item))

        before = self._roles()
        self._policy.store.put(roles, Timestamp.of(self._clock.now()))
        after = self._roles()

        if before != after:
            self._record(
                call,
                AuditEvent.TWO_FACTOR_POLICY_CHANGED,
                None,
                before={"roles": before},
                after={"roles": after},
            )

        return PanelResponse.json(200, {"policy": {"roles": after}})

    def _roles(self) -> list[str]:
        return [role.value for role in self._policy.store.roles()]

    def _find(self, call: PanelCall) -> Account | None:
        id = call.params["id"]

        return self._accounts.find(int(id)) if id.isascii() and id.isdigit() else None

    def _record(
        self,
        call: PanelCall,
        event: AuditEvent,
        target: str | None,
        *,
        before: dict[str, object] | None = None,
        after: dict[str, object] | None = None,
    ) -> None:
        self._audit.record(
            call, event, AuditActor.account(call.account()), target, before=before, after=after
        )


_ACCESS: Final = {"role": ("required", "string", f"in:{_ROLES}"), "permissions": ("array",)}


def _permissions(data: dict[str, object]) -> Permissions | None:
    """The permissions ticked; None (the role's preset) when not given. Invalid for one unknown."""
    listed = data.get("permissions")

    if not isinstance(listed, list | dict):
        return None

    ticked = items(listed)

    for index, item in enumerate(ticked):
        if not isinstance(item, str):
            raise Invalid.one(
                f"permissions.{index}", f"The permissions.{index} field must be a string."
            )

    try:
        return Permissions.of(ticked)
    except ValueError as error:
        raise Invalid.one("permissions", str(error)) from error


def _audited(account: Account) -> dict[str, object]:
    """What the audit log keeps of an account (PHP: AuditedValues::account)."""
    return {
        "name": account.name,
        "role": account.role.value,
        "permissions": account.permissions.to_list(),
    }
