"""Whole-second UTC times, the precision every store keeps."""

from datetime import UTC, datetime, timedelta
from typing import Final, final

EPOCH: Final = datetime(1970, 1, 1, tzinfo=UTC)
_SECOND: Final = timedelta(seconds=1)


@final
class Timestamp:
    """Whole-second UTC times, the precision every store keeps.

    Stores save times as Unix timestamps, so records are built with these
    helpers: a record read back from any store equals the one saved.
    """

    @staticmethod
    def at(timestamp: int) -> datetime:
        """The UTC time of a Unix timestamp. A bool is refused, as PHP's strict types do."""
        reject_bool(timestamp)
        return EPOCH + timedelta(seconds=timestamp)

    @staticmethod
    def truncate(time: datetime) -> datetime:
        """``time`` in UTC without its fraction of a second."""
        return Timestamp.at(Timestamp.of(time))

    @staticmethod
    def nullable(timestamp: int | None) -> datetime | None:
        return None if timestamp is None else Timestamp.at(timestamp)

    @staticmethod
    def of(time: datetime) -> int:
        """The Unix timestamp of ``time``, rounded down (PHP's getTimestamp()).

        Raises ValueError for a naive datetime, whose moment is unknown.
        """
        if time.tzinfo is None or time.utcoffset() is None:
            msg = "A naive datetime has no time zone; pass an aware one (UTC)."
            raise ValueError(msg)
        return (time - EPOCH) // _SECOND

    @staticmethod
    def plus(time: datetime, seconds: int) -> datetime:
        """``time`` once ``seconds`` have elapsed, in its own time zone.

        PHP's ``modify('+N seconds')``. Python adds a timedelta to an aware
        datetime on its wall clock, which a daylight saving change skews by
        an hour; this adds elapsed seconds. Raises ValueError for a naive
        datetime and TypeError for a bool.
        """
        reject_bool(seconds)
        Timestamp.of(time)  # refuses a naive datetime
        return (time.astimezone(UTC) + timedelta(seconds=seconds)).astimezone(time.tzinfo)


def reject_bool(value: object) -> None:
    """Raise TypeError for a bool, which Python takes as an int and PHP's strict types do not."""
    if isinstance(value, bool):
        msg = "Expected an int, bool given."
        raise TypeError(msg)
