"""What may be done to an AccessResource: the columns of the permission matrix."""

from enum import StrEnum


class AccessAction(StrEnum):
    """What may be done to an AccessResource: the columns of the permission matrix.

    EXPORT, SYNC and TEST exist only where the resource has them (logs:export,
    edge:sync, edge:test).
    """

    VIEW = "view"
    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"
    EXPORT = "export"
    SYNC = "sync"
    TEST = "test"
