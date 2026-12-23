"""Signing in and out of the admin panel: the contract's ``/api/auth`` operations."""

from typing import final

from shieldon.enums.audit_event import AuditEvent
from shieldon.enums.two_factor_method import TwoFactorMethod
from shieldon.panel.accounts.account import Account
from shieldon.panel.accounts.accounts import Accounts
from shieldon.panel.api import answers
from shieldon.panel.api.validation import Invalid, body, validate
from shieldon.panel.audit.audit_record import AuditActor
from shieldon.panel.audit.auditor import Auditor
from shieldon.panel.auth.login_throttle import LoginThrottle
from shieldon.panel.auth.panel_auth import PanelAuth
from shieldon.panel.auth.two_factor import TwoFactor
from shieldon.panel.call import PanelCall
from shieldon.panel.response import PanelResponse
from shieldon.panel.sessions.sessions import Sessions

_CODE = ("required", "string", "max:32")


@final
class AuthApi:
    """Signing in and out (PHP: Http\\Panel\\AuthController).

    A wrong username and a wrong password get the same answer, after the
    same work (``Accounts.attempt()``), and count alike towards the
    throttle, so nothing says whether an account exists. Passwords and
    codes are never logged. The audit records every sign-in and sudo
    confirmation (with the second factor used, and the recovery codes
    left after one of those), every failed password or code (with the
    username tried, for a password) and every sign-out.
    """

    __slots__ = ("_accounts", "_audit", "_auth", "_throttle", "_two_factor")

    def __init__(
        self,
        accounts: Accounts,
        auth: PanelAuth,
        two_factor: TwoFactor,
        throttle: LoginThrottle,
        audit: Auditor,
    ) -> None:
        self._accounts = accounts
        self._auth = auth
        self._two_factor = two_factor
        self._throttle = throttle
        self._audit = audit

    def session(self, call: PanelCall) -> PanelResponse:
        """getSession: who is signed in, and what they may do."""
        return PanelResponse.json(200, self.state(call))

    def login(self, call: PanelCall) -> PanelResponse:
        """login {username, password}: signed in, or a code next (state ``two_factor``)."""
        given = validate(
            body(call.request),
            {
                "username": ("required", "string", "max:64"),
                "password": ("required", "string", f"max:{Accounts.MAX_PASSWORD}"),
            },
        )
        username, password = str(given["username"]), str(given["password"])
        wait = self._throttle.password_wait(call.ip, username)

        if wait > 0:
            return answers.too_many(wait)

        account = self._accounts.attempt(username, password)

        if account is None:
            self._throttle.failed_password(call.ip, username)
            self._audit.record(call, AuditEvent.LOGIN_FAILED, AuditActor.guest(), username)

            raise Invalid.one("username", "These credentials do not match an account.")

        self._throttle.passed(call.ip, username)

        if account.two_factor:
            call.session = self._auth.challenge(call.session, account)
            call.actor = None
        else:
            self._sign_in(call, account)
            self._audit.record(
                call,
                AuditEvent.LOGIN,
                AuditActor.account(account),
                account.username,
                after={"two_factor": False},
            )

        call.renew = True

        return PanelResponse.json(200, self.state(call))

    def verify_two_factor(self, call: PanelCall) -> PanelResponse:
        """verifyTwoFactor {code}: the second step, a code from the app or a recovery code."""
        code = str(validate(body(call.request), {"code": _CODE})["code"])
        account, call.session = self._auth.challenged(call.session)

        if account is None:
            return PanelResponse.json(401, {"message": "Sign in again.", "reason": "expired"})

        wait = self._throttle.code_wait(call.ip, account)

        if wait > 0:
            return answers.too_many(wait)

        method = self._two_factor.verify(account, code)

        if method is None:
            self._throttle.failed_code(call.ip, account)
            self._audit.record(
                call, AuditEvent.TWO_FACTOR_FAILED, AuditActor.account(account), account.username
            )

            raise Invalid.one("code", "This code is not valid.")

        self._throttle.passed_code(call.ip, account)
        self._sign_in(call, account)
        call.renew = True
        self._audit.record(
            call,
            AuditEvent.LOGIN,
            AuditActor.account(account),
            account.username,
            after={"two_factor": True, **self._used(account, method)},
        )

        return PanelResponse.json(200, self.state(call))

    def logout(self, call: PanelCall) -> PanelResponse:
        """logout: a guest again, on a new session id with a new CSRF token."""
        if call.actor is not None:
            self._audit.record(call, AuditEvent.LOGOUT, AuditActor.account(call.actor.account))

        call.session = Sessions.new_csrf_token(self._auth.logout(call.session))
        call.actor = None
        call.renew = True

        return PanelResponse.json(200, self.state(call))

    def confirm_password(self, call: PanelCall) -> PanelResponse:
        """confirmPassword {password} or {code}: sudo mode for 15 minutes."""
        given = validate(
            body(call.request),
            {
                "password": (
                    "required_without:code",
                    "string",
                    f"max:{Accounts.MAX_PASSWORD}",
                ),
                "code": ("required_without:password", "string", "max:32"),
            },
        )
        # Behind the "setup" guard: someone is signed in.
        account = call.account()
        wait = self._throttle.code_wait(call.ip, account)

        if wait > 0:
            return answers.too_many(wait)

        field = "password" if "password" in given else "code"
        used: dict[str, object] | None = None

        if field == "code":
            method = self._two_factor.verify(account, str(given["code"]))
            used = None if method is None else self._used(account, method)
        elif self._accounts.verify_password(account, str(given["password"])):
            used = {"with": "password"}

        if used is None:
            self._throttle.failed_code(call.ip, account)
            self._audit.record(
                call,
                AuditEvent.CONFIRM_FAILED,
                AuditActor.account(account),
                account.username,
                after={"with": field},
            )

            raise Invalid.one(
                field,
                "This password is not right." if field == "password" else "This code is not valid.",
            )

        self._throttle.passed_code(call.ip, account)
        call.session = self._auth.confirm(call.session)
        call.renew = True
        self._audit.record(
            call, AuditEvent.CONFIRMED, AuditActor.account(account), account.username, after=used
        )

        return PanelResponse.json(200, {"confirmed": True})

    def state(self, call: PanelCall) -> dict[str, object]:
        """The contract's ``Session``: who is signed in, and what they may do."""
        actor = call.actor

        if actor is not None:
            state = "two_factor_setup" if actor.must_set_up_two_factor else "signed_in"
        else:
            challenged, call.session = self._auth.challenged(call.session)
            state = "guest" if challenged is None else "two_factor"

        return {
            "mode": "shieldon",
            "state": state,
            "user": None if actor is None else answers.account(actor.account),
            "app_user": None,
            "permissions": [] if actor is None else actor.permissions.to_list(),
            # No Owner yet: the login page explains the shieldon admin command.
            "setup_required": actor is None and not self._accounts.has_owner(),
            "session_minutes": self._auth.session_minutes,
            "csrf_token": call.session.csrf_token,
        }

    def _sign_in(self, call: PanelCall, account: Account) -> None:
        call.session = self._auth.login(call.session, account, call.ip or None)
        call.actor, call.session = self._auth.actor(call.session)

    def _used(self, account: Account, method: TwoFactorMethod) -> dict[str, object]:
        """What the audit keeps of a second factor that passed: its kind, the codes left."""
        if method is TwoFactorMethod.RECOVERY_CODE:
            return {"with": method.value, "codes_left": self._two_factor.recovery_left(account)}

        return {"with": method.value}
