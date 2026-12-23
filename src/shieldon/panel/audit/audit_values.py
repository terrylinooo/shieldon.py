"""What the audit log's stores keep of a record: the same cut-offs in memory and in SQL."""

import json
from typing import Final

from shieldon.enums.audit_actor_type import AuditActorType
from shieldon.panel.audit.audit_entry import AuditEntry
from shieldon.panel.audit.audit_query import AuditQuery
from shieldon.panel.audit.audit_record import AuditActor, AuditRecord

# The columns' lengths, as PHP's AuditStore cuts them.
MAX_ACTOR_ID: Final = 64
MAX_ACTOR_NAME: Final = 191
MAX_TARGET: Final = 255
MAX_IP: Final = 45
MAX_USER_AGENT: Final = 512


def entry(entry_id: int, record: AuditRecord) -> AuditEntry:
    """The entry ``record`` becomes under ``entry_id``, each text cut to its column."""
    actor = record.actor

    return AuditEntry(
        id=entry_id,
        actor=AuditActor(
            actor.type,
            None if actor.id is None else actor.id[:MAX_ACTOR_ID],
            actor.name[:MAX_ACTOR_NAME],
        ),
        event=record.event.value,
        resource=record.event.resource(),
        target=_cut(record.target, MAX_TARGET),
        before=_copy(record.before),
        after=_copy(record.after),
        ip=_cut(record.ip, MAX_IP),
        user_agent=_cut(record.user_agent, MAX_USER_AGENT),
        created_at=record.at,
    )


def matches(entry: AuditEntry, query: AuditQuery) -> bool:
    """Whether ``query`` asks for ``entry`` (its actor's name holds ``actor``, in any case)."""
    return (
        (not query.actor or query.actor.lower() in entry.actor.name.lower())
        and (query.resource is None or entry.resource == query.resource)
        and (query.event is None or entry.event == query.event)
        and (query.since is None or entry.created_at >= query.since)
        and (query.until is None or entry.created_at < query.until)
    )


def encode(value: dict[str, object] | None) -> str | None:
    return None if value is None else json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def decode(value: object) -> dict[str, object] | None:
    """A stored object, or None for anything else (as PHP's json_decode() of a bad value)."""
    if not isinstance(value, str):
        return None

    try:
        decoded = json.loads(value)
    except ValueError:
        return None

    return decoded if isinstance(decoded, dict) else None


def actor_type(value: object) -> AuditActorType:
    """A stored actor type; a guest for one this version does not know."""
    try:
        return AuditActorType(str(value))
    except ValueError:
        return AuditActorType.GUEST


def _cut(value: str | None, length: int) -> str | None:
    return None if value is None else value[:length]


def _copy(value: dict[str, object] | None) -> dict[str, object] | None:
    """A copy no caller shares: what was recorded stays as it was."""
    return decode(encode(value))
