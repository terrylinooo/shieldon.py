"""Posts a form to a CAPTCHA provider's verification endpoint."""

from collections.abc import Mapping
from typing import Protocol


class FormPoster(Protocol):
    """Posts a form to a CAPTCHA provider's verification endpoint and returns its JSON answer.

    Core ships ``UrllibFormPoster`` over any ``HttpClient`` (both arrive in
    stage 5 of the port). An
    implementation bounds the request with a short timeout: it runs while
    the visitor waits.
    """

    def post(self, url: str, fields: Mapping[str, str]) -> dict[str, object] | None:
        """POST ``fields`` form-encoded to ``url`` and return the decoded JSON object.

        None when the request fails, the status is not 2xx or the body is
        not a JSON object.
        """
