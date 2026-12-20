"""Passes the answer "human" and records how often it was asked."""

from collections.abc import Mapping
from typing import final

from shieldon.captcha.form_options import FormOptions
from shieldon.inspection.visitor import Visitor


@final
class FakeCaptcha:
    """A ``CaptchaInterface`` that passes the answer "human"."""

    def __init__(self) -> None:
        self.verified = 0

    def form(self, visitor: Visitor, options: FormOptions) -> str:
        return '<input name="answer" aria-label="Answer">'

    def verify(self, visitor: Visitor, input: Mapping[str, object]) -> bool:
        self.verified += 1
        return input.get("answer") == "human"
