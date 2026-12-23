"""Where the configuration keeps the stores' tables: ``database.driver``."""

from enum import StrEnum


class DatabaseDriver(StrEnum):
    """Where the configuration keeps the stores' tables: ``database.driver``.

    ``MEMORY`` keeps everything in the process (tests, demos): nothing
    survives a restart and the processes of a server share nothing.
    ``SQLITE`` opens a file with the standard library's sqlite3; ``MY_SQL``
    and ``POSTGRE_SQL`` run on a connection the application gives. The
    SQL values are PDO's driver names, as ``Dialect``'s.
    """

    MEMORY = "memory"
    SQLITE = "sqlite"
    MY_SQL = "mysql"
    POSTGRE_SQL = "pgsql"
