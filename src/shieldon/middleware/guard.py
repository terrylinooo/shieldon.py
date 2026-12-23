"""What the middleware answers: nothing for an allowed visitor, a page for the others."""

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Final, cast, final
from urllib.parse import parse_qsl

from shieldon import _php
from shieldon.actions.resolve_challenge import ResolveChallenge
from shieldon.captcha.captcha_interface import CaptchaInterface
from shieldon.captcha.form_options import FormOptions
from shieldon.captcha.has_styles import HasStyles
from shieldon.captcha.html import Html
from shieldon.enums.action import Action
from shieldon.enums.challenge_outcome import ChallengeOutcome
from shieldon.firewall import Firewall
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.middleware.pages import DefaultPages, Pages

type FormOptionsFactory = Callable[[Visitor, bool], FormOptions]
# Reads the visitor's session id from a WSGI environ or an ASGI scope.
type SessionId = Callable[[Mapping[str, Any]], str | None]
# What the adapters take: one Guard, or a function that gives the one in force.
type GuardSource = Guard | Callable[[], Guard]
# A CAPTCHA, or a function that gives the one in force (None: none).
type CaptchaSource = CaptchaInterface | Callable[[], CaptchaInterface | None]

_MAX_FIELDS: Final = 100
# Laravel's ReturnPath: a path from the root, not "//" or "/\", with no backslash,
# white space or control character.
_RETURN_PATH: Final = re.compile(r"/(?![/\\])[^\\\x00-\x20\x7f]*")
# What may stay as it is in a Location header: printable ASCII but space, quotes,
# angle brackets, the backslash and the other characters RFC 3986 never allows.
_UNSAFE: Final = re.compile(r"""[^!#$%&'()*+,\-./0-9:;=?@A-Z\[\]_a-z~]""")


@final
@dataclass(frozen=True, slots=True)
class GuardResponse:
    """A complete HTTP answer: the status, the headers and the body."""

    status: int
    headers: tuple[tuple[str, str], ...]
    body: bytes


def _default_options(visitor: Visitor, retry: bool) -> FormOptions:
    return FormOptions("en", retry=retry)


@final
class Guard:
    """What the middleware answers: nothing for an allowed visitor, a page for the others.

    The protocol adapters (``WsgiMiddleware``, ``AsgiMiddleware``) build the
    Visitor and, as Laravel's ``FirewallMiddleware`` does:

    - for the challenge form (a POST to ``challenge_path``, see
      ``is_challenge_form()``), send what ``answer()`` returns, without
      inspecting the request: an answer is not one more request for the
      filters and the escalation to count, and is never logged as a
      blocked visit;
    - for any other request, ask ``inspect()``, and for a visitor who is
      not allowed send what ``respond()`` returns instead of calling the
      application.

    The answers:

    - DENY: the blocked page, 403, with ``Retry-After`` when the verdict
      tells the visitor when to come back.
    - QUEUE: the blocked page, 503, with ``Retry-After`` likewise.
    - CHALLENGE with a CAPTCHA: the challenge page, 403, whose form posts
      to ``challenge_path`` with the page to go back to in the field
      ``return``. ``ResolveChallenge`` checks the answer: solved, the
      visitor is sent back (303) and gets through; wrong, the page again
      (422), saying so; denied (the address is banned for good), sent back
      too, where the firewall shows the blocked page.
    - CHALLENGE without a CAPTCHA: the blocked page, 403.

    Every page goes out with ``Cache-Control: no-store``, so no cache keeps
    one for other visitors. ``form_options`` gives the CAPTCHA its language,
    texts and CSP nonce per visitor; ``pages`` draws the pages.

    ``captcha`` may be a function that returns the CAPTCHA in force (None
    for none), called on each request that may need it: ``Setup.guard()``
    gives one that follows the ``captcha.driver`` the panel stores.
    """

    # Where the challenge form posts to by default (Laravel's shieldon/challenge route).
    CHALLENGE_PATH: Final = "/shieldon/challenge"
    # The form field that holds the page to go back to.
    RETURN_FIELD: Final = "return"
    # The longest page to go back to (Laravel's ReturnPath::MAX_LENGTH).
    MAX_RETURN_LENGTH: Final = 2048
    # The largest challenge form read; a larger body is not read at all.
    MAX_FORM_BYTES: Final = 65_536
    # Where the adapters put the verdict: the WSGI environ, the ASGI scope's "state".
    VERDICT: Final = "shieldon.verdict"

    __slots__ = ("_captcha", "_challenge_path", "_firewall", "_form_options", "_pages", "_resolve")

    def __init__(
        self,
        firewall: Firewall,
        *,
        captcha: CaptchaSource | None = None,
        resolve: ResolveChallenge | None = None,
        form_options: FormOptionsFactory | None = None,
        pages: Pages | None = None,
        challenge_path: str = CHALLENGE_PATH,
    ) -> None:
        """Raise ValueError for a CAPTCHA without the ResolveChallenge that checks it.

        ``challenge_path`` is where the challenge form posts to, below the
        application's mount point (SCRIPT_NAME, the ASGI ``root_path``): a
        plain path from the root other than "/", or ValueError.
        """
        if captcha is not None and resolve is None:
            msg = "A CAPTCHA needs a ResolveChallenge to check the answers."
            raise ValueError(msg)

        if (
            challenge_path == "/"
            or _return_path(challenge_path) != challenge_path
            or _location(challenge_path) != challenge_path
            or "?" in challenge_path
        ):
            msg = (
                f"The challenge path must be a plain path from the root, {challenge_path!r} given."
            )
            raise ValueError(msg)

        self._firewall = firewall
        self._captcha = _captcha_source(captcha)
        self._resolve = resolve
        self._form_options = form_options or _default_options
        self._pages: Pages = pages or DefaultPages()
        self._challenge_path = challenge_path

    @staticmethod
    def of(source: GuardSource) -> "Guard":
        """The Guard ``source`` gives: itself, or what the function returns now."""
        return source if isinstance(source, Guard) else source()

    def inspect(self, visitor: Visitor) -> Verdict:
        return self._firewall.inspect(visitor)

    def is_challenge_form(self, method: str, path: str) -> bool:
        """Whether the request is the challenge form: a POST to ``challenge_path``.

        ``path`` is the decoded path below the mount point (PATH_INFO). Only
        with a CAPTCHA; without one there is no form, and the path is
        inspected as any other.
        """
        return (
            method.upper() == "POST"
            and path == self._challenge_path
            and self._challenger() is not None
        )

    @staticmethod
    def parse_form(body: bytes, content_type: str) -> dict[str, str]:
        """The fields of an ``application/x-www-form-urlencoded`` body; empty for anything else.

        A field sent twice keeps its last value, as PHP's ``$_POST`` does.
        """
        media_type = content_type.split(";", 1)[0].strip().lower()

        if media_type != "application/x-www-form-urlencoded" or len(body) > Guard.MAX_FORM_BYTES:
            return {}

        try:
            return dict(
                parse_qsl(
                    body.decode("utf-8", "replace"),
                    keep_blank_values=True,
                    max_num_fields=_MAX_FIELDS,
                )
            )
        except ValueError:
            return {}

    def respond(
        self, visitor: Visitor, verdict: Verdict, target: str, base: str = ""
    ) -> GuardResponse:
        """The answer for a visitor who is not allowed.

        ``target`` is the request's path from the site's root and its query,
        percent-encoded: the page the challenge form sends the visitor back
        to (anything that could leave the site becomes "/"). ``base`` is the
        mount point (SCRIPT_NAME, the ASGI ``root_path``), percent-encoded,
        put before ``challenge_path`` in the form's action.
        """
        if verdict.is_allowed():
            msg = "An allowed visitor goes on to the application: there is no answer to send."
            raise ValueError(msg)

        challenger = self._challenger() if verdict.action is Action.CHALLENGE else None

        if challenger is not None:
            captcha, _ = challenger
            return self._challenge_page(captcha, visitor, verdict, _return_path(target), base)

        return self._blocked(verdict)

    def answer(self, visitor: Visitor, form: Mapping[str, str], base: str = "") -> GuardResponse:
        """The answer to the challenge form (Laravel's ``ChallengeController``).

        ``form`` is the posted form (``parse_form()``), ``base`` as in
        ``respond()``. Raises ValueError without a CAPTCHA: there is no
        form to answer then (``is_challenge_form()`` is false).
        """
        challenger = self._challenger()

        if challenger is None:
            msg = "There is no challenge form without a CAPTCHA."
            raise ValueError(msg)

        captcha, resolve = challenger
        return_to = _return_path(form.get(self.RETURN_FIELD))

        if resolve(visitor, captcha, form) is ChallengeOutcome.FAILED:
            return self._challenge_page(captcha, visitor, None, return_to, base)

        # Passed, or denied: back to the page, where the firewall shows the blocked page.
        return GuardResponse(303, (("Location", _location(return_to)), *_NO_STORE), b"")

    def _challenger(self) -> tuple[CaptchaInterface, ResolveChallenge] | None:
        """The CAPTCHA in force and what checks its answers, or None without one."""
        captcha = self._captcha()

        if captcha is None or self._resolve is None:
            return None

        return captcha, self._resolve

    def _challenge_page(
        self,
        captcha: CaptchaInterface,
        visitor: Visitor,
        verdict: Verdict | None,
        return_to: str,
        base: str,
    ) -> GuardResponse:
        """The challenge page: 403 for a challenge, 422 after a wrong answer (no verdict)."""
        retry = verdict is None
        options = self._form_options(visitor, retry)
        fields = captcha.form(visitor, options)
        action = Html.escape(_location(base.rstrip("/") + self._challenge_path))
        markup = (
            f'<form method="post" action="{action}">'
            f'<input type="hidden" name="{self.RETURN_FIELD}" value="{Html.escape(return_to)}">'
            f"{fields}<button>Continue</button></form>"
        )
        styles = captcha.styles() if isinstance(captcha, HasStyles) else None

        return _html(422 if retry else 403, self._pages.challenge(markup, styles, options), verdict)

    def _blocked(self, verdict: Verdict) -> GuardResponse:
        status = 503 if verdict.action is Action.QUEUE else 403

        return _html(status, self._pages.blocked(verdict), verdict)


_NO_STORE: Final = (("Cache-Control", "no-store"),)


def _captcha_source(captcha: CaptchaSource | None) -> Callable[[], CaptchaInterface | None]:
    """``captcha`` as a function: a CAPTCHA has a ``form()``, a function gives one."""
    if captcha is None or hasattr(captcha, "form"):
        fixed = cast(CaptchaInterface | None, captcha)

        return lambda: fixed

    return captcha


def _html(status: int, page: str, verdict: Verdict | None) -> GuardResponse:
    headers = [
        ("Content-Type", "text/html; charset=utf-8"),
        ("X-Content-Type-Options", "nosniff"),
        *_NO_STORE,
    ]
    retry_after = None if verdict is None else verdict.visible_context().get("retry_after")

    if _php.is_int(retry_after):
        headers.append(("Retry-After", str(retry_after)))

    return GuardResponse(status, tuple(headers), page.encode("utf-8", "replace"))


def _return_path(value: object) -> str:
    """Laravel's ``ReturnPath::from()``: a path on this site, or "/".

    Anything that could leave the site (a scheme, "//host", a backslash,
    white space or control characters) becomes "/", so neither the page
    nor the form can serve as an open redirect.
    """
    if (
        not isinstance(value, str)
        or len(_php.utf8_bytes(value)) > Guard.MAX_RETURN_LENGTH
        or _RETURN_PATH.fullmatch(value) is None
    ):
        return "/"

    return value


def _location(path: str) -> str:
    """``path`` with the characters a header must not carry percent-encoded (as UTF-8)."""
    return _UNSAFE.sub(lambda m: "".join(f"%{b:02X}" for b in _php.utf8_bytes(m[0])), path)
