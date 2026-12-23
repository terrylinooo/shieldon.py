"""What the place a kind of data is kept in means for a site of several processes."""

from enum import StrEnum


class StorageStatus(StrEnum):
    """What a place of the System page's storage means (the contract's ``StorageEntry.status``).

    PHP: Laravel\\Enums\\StorageStatus. This port uses ``DATABASE`` for a
    database server, ``SINGLE_SERVER`` for an SQLite file, ``SHARED`` for
    the application's cache, ``PER_REQUEST`` for the process's own memory,
    and ``CUSTOM`` for a store given in code.
    """

    SHARED = "shared"
    SINGLE_SERVER = "single_server"
    PER_REQUEST = "per_request"
    UNCACHED = "uncached"
    DATABASE = "database"
    CUSTOM = "custom"
    UNKNOWN = "unknown"
    UNDEFINED = "undefined"
