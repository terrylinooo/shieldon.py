"""The trap file on disk."""

import contextlib
import os
import stat as stat_module
import tempfile
from dataclasses import dataclass
from typing import ClassVar, final

from shieldon.honeypot.invalid_trap_file import InvalidTrapFile
from shieldon.honeypot.trap_set import TrapSet


@dataclass(frozen=True, slots=True)
class _Read:
    """What the file held when it was last read, with the stat that read it."""

    stamp: tuple[int, ...]
    traps: TrapSet | None
    problem: str | None


_MISSING = _Read((), None, "missing")


@final
class TrapFile:
    """The trap file on disk (TrapSet as JSON), read on requests and written by its generator.

    What an instance read is kept with it and used again for as long as the
    file's device, inode, size and times stay the same, so each ``load()``
    after the first costs one ``stat()`` of the file. Keep one instance for
    the process: a long-running worker parses the file once and picks up a
    new one on its next request.

    ``load()`` never raises: a missing file, one that cannot be read and one
    that does not hold a valid trap set all give None, and the stage does
    nothing (``problem()`` says why). Writing goes to a temporary file
    renamed over the old one, so a request never reads half a file.
    """

    # A trap file of the most traps is about 60 KB.
    MAX_BYTES: ClassVar[int] = 1_048_576

    def __init__(self, path: str | os.PathLike[str]) -> None:
        self.path = os.fspath(path)
        self._read: _Read | None = None

    def load(self) -> TrapSet | None:
        """The traps, or None when the file is missing or cannot be used."""
        return self._entry().traps

    def problem(self) -> str | None:
        """Why ``load()`` gives None ("missing", or what is wrong with the file).

        None when it gives the traps.
        """
        return self._entry().problem

    def exists(self) -> bool:
        return os.path.isfile(self.path)

    def write(self, traps: TrapSet) -> None:
        """Write ``traps`` over the file, at once.

        To a temporary file in the same directory, renamed into place. Raise
        RuntimeError when the file cannot be written.
        """
        directory = os.path.dirname(self.path) or "."

        if os.path.isdir(self.path):
            msg = f"Cannot write the trap file {self.path}: it is a directory."
            raise RuntimeError(msg)

        try:
            handle, temporary = tempfile.mkstemp(prefix=".shieldon-honeypot-", dir=directory)
        except OSError as error:
            msg = f"Cannot write the trap file in {directory}: the directory is not writable."
            raise RuntimeError(msg) from error

        try:
            with os.fdopen(handle, "w", encoding="utf-8") as file:
                file.write(traps.to_json())
            os.chmod(temporary, 0o640)
            os.replace(temporary, self.path)
        except OSError as error:
            with contextlib.suppress(OSError):
                os.unlink(temporary)
            msg = f"Cannot write the trap file {self.path}."
            raise RuntimeError(msg) from error

        self._read = None

    def _entry(self) -> _Read:
        try:
            stat = os.stat(self.path)
        except (OSError, ValueError):
            return _MISSING

        stamp = (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)

        if self._read is not None and self._read.stamp == stamp:
            return self._read

        traps, problem = self._parse(stat.st_size, stat_module.S_ISREG(stat.st_mode))
        self._read = _Read(stamp, traps, problem)

        return self._read

    def _parse(self, size: int, regular: bool) -> tuple[TrapSet | None, str | None]:
        if size > self.MAX_BYTES:
            return None, f"larger than {self.MAX_BYTES} bytes"

        # PHP's is_file(): a directory, a FIFO (whose open() would block the
        # request) or a device is not read.
        if not regular:
            return None, "cannot be read"

        try:
            with open(self.path, "rb") as file:
                data = file.read(self.MAX_BYTES + 1)
        except OSError:
            return None, "cannot be read"

        try:
            return TrapSet.from_json(data), None
        except InvalidTrapFile as error:
            return None, str(error)
