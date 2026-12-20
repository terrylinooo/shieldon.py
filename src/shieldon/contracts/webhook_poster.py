"""Posts a JSON body to a chat service's webhook or bot API."""

from collections.abc import Mapping
from typing import Protocol


class WebhookPoster(Protocol):
    """Posts a JSON body to a chat service's webhook or bot API.

    For the Slack, Discord and Telegram alert senders. Core ships
    ``UrllibWebhookPoster`` on any ``HttpClient``; a framework layer may
    post through its own HTTP client and reuse the senders as they are. An
    implementation bounds the request with a short timeout (the request
    that caused the alert waits for it) and never lets the URL, which holds
    the secret, into what it raises: build failures with ``AlertFailed``'s
    named constructors, which leave it out.
    """

    def post(self, channel: str, url: str, payload: Mapping[str, object]) -> None:
        """POST ``payload`` as JSON to ``url``, a secret.

        ``channel`` is the service, for error messages, such as "Slack";
        ``AlertChannels`` adds the channel's own name ("ops") when it
        reports. Raise ``AlertFailed`` when the request cannot be built or
        sent, or the answer is not 2xx.
        """
