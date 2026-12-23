"""The signed-in account's own password and second factor: the contract's ``/api/account``."""

from collections.abc import Callable
from typing import final

from shieldon.enums.audit_event import AuditEvent
from shieldon.panel.accounts.account_error import AccountError
from shieldon.panel.accounts.accounts import Accounts
from shieldon.panel.api import answers
from shieldon.panel.api.validation import Invalid, body, validate
from shieldon.panel.audit.audit_record import AuditActor
from shieldon.panel.audit.auditor import Auditor
from shieldon.panel.auth.login_throttle import LoginThrottle
from shieldon.panel.auth.panel_auth import PanelAuth
from shieldon.panel.auth.two_factor import TwoFactor
from shieldon.panel.auth.two_factor_policy import TwoFactorPolicy
from shieldon.panel.call import PanelCall
from shieldon.panel.response import PanelResponse


@final
class AccountApi:
    """The signed-in account's own password and second factor (PHP: Http\\Panel\\AccountController).

    The TOTP secret, its otpauth URI and the recovery codes are in one
    answer each, and never again. The audit records each change, never
    the password, the secret or the codes.
    """

    __slots__ = ("_accounts", "_audit", "_auth", "_policy", "_throttle", "_two_factor")

    def __init__(
        self,
        accounts: Accounts,
        auth: PanelAuth,
        two_factor: TwoFactor,
        policy: TwoFactorPolicy,
        throttle: LoginThrottle,
        audit: Auditor,
    ) -> None:
        self._accounts = accounts
        self._auth = auth
        self._two_factor = two_factor
        self._policy = policy
        self._throttle = throttle
        self._audit = audit

    def show(self, call: PanelCall) -> PanelResponse:
        """getAccount: the account, and where its second factor stands."""
        account = call.account()

        return PanelResponse.json(
            200,
            {
                "data": answers.account(account),
                "two_factor": {
                    "enabled": account.two_factor,
                    "required": self._policy.requires(account),
                    "recovery_left": self._two_factor.recovery_left(account)
                    if account.two_factor
                    else 0,
                },
            },
        )

    def change_password(self, call: PanelCall) -> PanelResponse:
        """changePassword: the account's other sessions end; this one stays, on a new id."""
        account = call.account()
        given = validate(
            body(call.request),
            {
                "current_password": ("required", "string", f"max:{Accounts.MAX_PASSWORD}"),
                "password": ("required", "string", "confirmed"),
            },
        )
        wait = self._throttle.code_wait(call.ip, account)

        if wait > 0:
            return answers.too_many(wait)

        if not self._accounts.verify_password(account, str(given["current_password"])):
            self._throttle.failed_code(call.ip, account)
            self._record(call, AuditEvent.CONFIRM_FAILED, after={"with": "current_password"})

            raise Invalid.one("current_password", "This password is not right.")

        _refused(lambda: self._accounts.set_password(account, str(given["password"])))
        call.session = self._auth.sign_in(call.session, account)
        call.actor, call.session = self._auth.actor(call.session)
        call.renew = True
        self._record(call, AuditEvent.PASSWORD_CHANGED)

        return PanelResponse.json(200, {"csrf_token": call.session.csrf_token})

    def begin_two_factor(self, call: PanelCall) -> PanelResponse:
        """beginTwoFactor: a new secret and its otpauth URI; nothing changes until confirmed."""
        account = call.account()
        secret = _refused(lambda: self._two_factor.begin(account))

        return PanelResponse.json(200, dict(secret))

    def confirm_two_factor(self, call: PanelCall) -> PanelResponse:
        """confirmTwoFactor {code}: on, with its recovery codes."""
        account = call.account()
        code = str(validate(body(call.request), {"code": ("required", "string", "max:32")})["code"])
        wait = self._throttle.code_wait(call.ip, account)

        if wait > 0:
            return answers.too_many(wait)

        codes = self._two_factor.confirm(account, code)

        if codes is None:
            self._throttle.failed_code(call.ip, account)
            self._record(call, AuditEvent.TWO_FACTOR_SETUP_FAILED)

            raise Invalid.one(
                "code",
                "This code is not valid. Check the time on your phone, and scan the QR code "
                "again if it still fails.",
            )

        self._throttle.passed_code(call.ip, account)
        self._record(call, AuditEvent.TWO_FACTOR_ENABLED)

        return PanelResponse.json(200, {"recovery_codes": codes})

    def regenerate_recovery_codes(self, call: PanelCall) -> PanelResponse:
        """regenerateRecoveryCodes: new codes in place of the old."""
        account = call.account()
        codes = _refused(lambda: self._two_factor.regenerate(account))
        self._record(call, AuditEvent.RECOVERY_CODES_REGENERATED)

        return PanelResponse.json(200, {"recovery_codes": codes})

    def disable_two_factor(self, call: PanelCall) -> PanelResponse:
        """disableTwoFactor: off, unless the account's role must use it."""
        account = call.account()

        if self._policy.requires(account):
            raise Invalid.one("two_factor", "Two-factor authentication is required for your role.")

        self._two_factor.disable(account)
        self._record(call, AuditEvent.TWO_FACTOR_DISABLED)

        return PanelResponse(204)

    def _record(
        self, call: PanelCall, event: AuditEvent, *, after: dict[str, object] | None = None
    ) -> None:
        account = call.account()
        self._audit.record(call, event, AuditActor.account(account), account.username, after=after)


def _refused[T](change: Callable[[], T]) -> T:
    """``change()``, an AccountError answered as 422 under its input."""
    try:
        return change()
    except AccountError as error:
        raise Invalid.one(error.field, str(error)) from error
