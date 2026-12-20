"""How a CAPTCHA renders its form."""

import re
from collections.abc import Mapping
from types import MappingProxyType
from typing import Final, final

_LOCALE: Final = re.compile(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*")


@final
class FormOptions:
    """How a CAPTCHA renders its form.

    The visitor's language, the page's Content-Security-Policy nonce, the
    translated texts and whether the visitor's last try failed.

    Text keys are prefixed with the driver that shows them, so a new driver
    only needs entries in the language files: ``noscript`` (shared: shown
    when a CAPTCHA needs JavaScript and it is off), ``image.label`` and
    ``image.alt`` (the image CAPTCHA's field label and alternative text),
    ``pow.blocked``, ``pow.working``, ``pow.done``, ``pow.ready`` and
    ``pow.failed`` (the proof-of-work status before its script runs, while
    it works, once it submits, once it waits for the visitor and when it
    could not finish), ``slider.blocked``, ``slider.hint``, ``slider.track``,
    ``slider.done``, ``slider.ready``, ``slider.alt``, ``slider.handle``,
    ``slider.refresh`` and ``slider.locked`` (the slider puzzle's status
    before its script runs, its keyboard hint, the text in its track, the
    two finishing texts, the picture's alternative text, the names of the
    handle and the refresh button, and the miss limit's message, whose
    ``:minutes`` the driver fills in). A driver of your own uses a prefix of
    its own. Missing keys fall back to the driver's English.

    ``retry`` matters to drivers that send the form by themselves (the
    proof-of-work check, the slider). The image CAPTCHA and the providers'
    widgets never do: the visitor sends the form, on every page, so they
    need nothing different after a failed try.
    """

    __slots__ = ("_locale", "_nonce", "_retry", "_text")

    def __init__(
        self,
        locale: str = "en",
        nonce: str | None = None,
        text: Mapping[str, str] | None = None,
        retry: bool = False,
    ) -> None:
        """``locale`` is a tag such as "zh_TW" or "zh-TW"; anything else becomes "en".

        ``text`` holds translated texts by key. ``retry`` says the visitor's
        last answer failed: a driver that sends the form by itself waits for
        the visitor instead, so a check that keeps failing does not loop.
        """
        locale = locale.replace("_", "-")
        self._locale = locale if _LOCALE.fullmatch(locale) else "en"
        self._nonce = nonce
        self._text: Mapping[str, str] = MappingProxyType(dict(text or {}))
        self._retry = retry

    @property
    def locale(self) -> str:
        """The language as a BCP 47 tag, such as "en" or "zh-TW"."""
        return self._locale

    @property
    def nonce(self) -> str | None:
        """The page's CSP nonce, or None."""
        return self._nonce

    @property
    def retry(self) -> bool:
        """Whether the visitor's last answer failed."""
        return self._retry

    def text(self, key: str, default: str) -> str:
        """The translated text for ``key``, or ``default``."""
        return self._text.get(key, default)
