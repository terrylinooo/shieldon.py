"""How the panel's API writes its answers (PHP: Http\\Panel\\Json)."""

from datetime import UTC, datetime

from shieldon.panel.accounts.account import Account
from shieldon.panel.response import PanelResponse


def account(value: Account) -> dict[str, object]:
    """An account, without anything secret (the contract's ``Account``)."""
    return {
        "id": value.id,
        "username": value.username,
        "name": value.name,
        "role": value.role.value,
        "permissions": value.permissions.to_list(),
        "custom": value.is_custom(),
        "two_factor": value.two_factor,
        "last_login_at": timestamp(value.last_login_at),
        "last_login_ip": value.last_login_ip,
        "created_at": timestamp(value.created_at),
    }


def timestamp(value: int | None) -> str | None:
    """A Unix timestamp as the contract writes times: ``2026-12-01T08:30:00+00:00``."""
    return None if value is None else datetime.fromtimestamp(value, UTC).isoformat()


def too_many(seconds: int) -> PanelResponse:
    """429 for too many sign-in, code or password attempts (the sign-in throttle)."""
    return PanelResponse.json(
        429,
        {
            "message": f"Too many attempts. Try again in {seconds} seconds.",
            "reason": "throttled",
            "retry_after": seconds,
        },
    ).with_headers(("Retry-After", str(seconds)))


def invalid(errors: dict[str, list[str]]) -> PanelResponse:
    """422 as Laravel words it: the first message, "(and N more errors)", the messages by input."""
    messages = [message for listed in errors.values() for message in listed]
    more = len(messages) - 1
    message = messages[0]

    if more > 0:
        message += f" (and {more} more error{'s' if more > 1 else ''})"

    return PanelResponse.json(422, {"message": message, "errors": errors})
