"""How the panel's API writes its answers (PHP: Http\\Panel\\Json)."""

import math
from datetime import UTC, datetime

from shieldon.edge.edge_sync_record import EdgeSyncRecord
from shieldon.logs.log_entry import LogEntry
from shieldon.panel.accounts.account import Account
from shieldon.panel.audit.audit_entry import AuditEntry
from shieldon.panel.response import PanelResponse
from shieldon.queries.dashboard_stats import DashboardStats
from shieldon.rules.rule import Rule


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


def time(value: datetime | None) -> str | None:
    """A moment as the contract writes times: in UTC, to the second."""
    return None if value is None else value.astimezone(UTC).replace(microsecond=0).isoformat()


def rule(value: Rule, now: datetime) -> dict[str, object]:
    """A stored rule (the contract's ``Rule``)."""
    return {
        "ip": value.ip,
        "type": value.type.value,
        "reason": value.reason.value,
        "created_at": time(value.created_at),
        "expires_at": time(value.expires_at),
        "seconds_left": value.seconds_left(now),
        "attempts": value.attempts,
        "last_attempt_at": time(value.last_attempt_at),
    }


def log(entry: LogEntry) -> dict[str, object]:
    """A firewall log entry (the contract's ``LogEntry``)."""
    return {
        "id": entry.id,
        "ip": entry.ip,
        "action": entry.action.value,
        "reason": None if entry.reason is None else entry.reason.value,
        "detail": entry.detail,
        "method": entry.method,
        "path": entry.path,
        "user_agent": entry.user_agent,
        "occurred_at": time(entry.occurred_at),
    }


def audit(entry: AuditEntry) -> dict[str, object]:
    """An audit log entry (the contract's ``AuditEntry``); it holds no secret."""
    return {
        "id": entry.id,
        "actor": {"type": entry.actor.type.value, "id": entry.actor.id, "name": entry.actor.name},
        "event": entry.event,
        "resource": entry.resource,
        "target": entry.target,
        "before": entry.before,
        "after": entry.after,
        "ip": entry.ip,
        "user_agent": entry.user_agent,
        "created_at": timestamp(entry.created_at),
    }


def dashboard(stats: DashboardStats) -> dict[str, object]:
    """The dashboard's figures (the contract's ``DashboardStats``)."""
    return {
        "generated_at": time(stats.generated_at),
        "days": stats.days,
        "rules": stats.rules,
        "last_day": stats.last_day,
        "period": stats.period,
        "daily": [{"since": time(day.since), "count": day.count} for day in stats.daily],
    }


def edge_sync(record: EdgeSyncRecord) -> dict[str, object]:
    """The last sync of one edge provider (the contract's ``EdgeSync``)."""
    return {
        "name": record.name,
        "provider": record.provider,
        "synced_at": time(record.synced_at),
        "succeeded": record.succeeded(),
        "added": record.added,
        "removed": record.removed,
        "unchanged": record.unchanged,
        "duplicates": record.duplicates,
        "excluded": dict(record.excluded),
        "over_cap": record.over_cap,
        "held": record.held,
        "error": record.error,
    }


def paging(total: int, page: int, per_page: int) -> dict[str, int]:
    """A list's ``meta`` (the contract's ``Paging``): ``last_page`` is at least 1."""
    return {
        "total": total,
        "page": page,
        "per_page": per_page,
        "last_page": max(1, math.ceil(total / per_page)),
    }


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


def not_found() -> PanelResponse:
    """404 as the router answers a JSON request: an empty message."""
    return PanelResponse.json(404, {"message": ""})


def forbidden(permission: str) -> PanelResponse:
    """403 naming the permission missing (PHP: PanelAuth::authorize)."""
    return PanelResponse.json(
        403,
        {
            "message": "You do not have permission to do this.",
            "reason": "forbidden",
            "permission": permission,
        },
    )


def confirm() -> PanelResponse:
    """423: the password is to be confirmed first, sudo mode (PHP: RequireConfirmation)."""
    return PanelResponse.json(
        423, {"message": "Confirm your password to continue.", "reason": "confirm"}
    )
