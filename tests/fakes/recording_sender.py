"""An AlertSender that keeps every alert, or raises what it is given."""

from typing import final

from shieldon.alerts.alert import Alert


@final
class RecordingSender:
    """Keeps every alert, or raises what it is given."""

    def __init__(self, failure: Exception | None = None) -> None:
        self.alerts: list[Alert] = []
        self._failure = failure

    def send(self, alert: Alert) -> None:
        if self._failure is not None:
            raise self._failure

        self.alerts.append(alert)

    def subjects(self) -> list[str]:
        return [alert.subject for alert in self.alerts]
