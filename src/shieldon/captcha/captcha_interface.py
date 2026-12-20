"""A CAPTCHA a challenged visitor solves to prove they are a person."""

from collections.abc import Mapping
from typing import Protocol

from shieldon.captcha.form_options import FormOptions
from shieldon.inspection.visitor import Visitor


class CaptchaInterface(Protocol):
    """A CAPTCHA a challenged visitor solves to prove they are a person.

    A driver renders its part of the challenge form and later checks what
    the visitor sent back. Drivers keep no state between the two calls in
    the process, so the form and the answer may be handled by different
    workers.
    """

    def form(self, visitor: Visitor, options: FormOptions) -> str:
        """The form fields and scripts of the challenge.

        An HTML fragment placed inside a ``<form method="post">``. Every
        value in it is escaped.
        """

    def verify(self, visitor: Visitor, input: Mapping[str, object]) -> bool:
        """Whether the posted form fields (the parsed request body) solve the challenge.

        Any error (a missing field, a provider that cannot be reached) is a
        failure, never a pass.
        """
