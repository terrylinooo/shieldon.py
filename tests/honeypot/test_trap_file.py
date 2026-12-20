import os
import stat
import time
from datetime import UTC, datetime
from pathlib import Path

import pytest

from shieldon.honeypot.trap import Trap
from shieldon.honeypot.trap_file import TrapFile
from shieldon.honeypot.trap_set import TrapSet

TRAPS = TrapSet(
    [Trap("/checkout/paypal/capture/7f3a9c2e", "paypal", "checkoutPaypalCapture")],
    datetime(2026, 12, 13, 8, tzinfo=UTC),
)


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return tmp_path / "shieldon-honeypot.json"


def test_writes_the_traps_and_reads_them_back(path: Path) -> None:
    file = TrapFile(path)
    file.write(TRAPS)
    loaded = file.load()

    assert file.exists()
    assert loaded is not None
    assert loaded.traps == TRAPS.traps
    assert file.problem() is None
    assert path.read_text(encoding="utf-8") == TRAPS.to_json()
    assert stat.S_IMODE(path.stat().st_mode) == 0o640
    # Only the file: the temporary one was renamed into place.
    assert [entry.name for entry in path.parent.iterdir()] == ["shieldon-honeypot.json"]


def test_does_nothing_without_a_file(path: Path) -> None:
    file = TrapFile(path)

    assert not file.exists()
    assert file.load() is None
    assert file.problem() == "missing"


@pytest.mark.parametrize(
    ("contents", "problem"),
    [
        pytest.param("nope", "not valid JSON", id="not JSON"),
        pytest.param('{"version": 9}', '"version": 1', id="another version"),
        pytest.param(
            '{"version": 1, "generated_at": "2026-12-13T08:00:00Z", "traps": '
            '[{"path": "/", "family": "x", "name": "x"}]}',
            "is not a trap path",
            id="a bad path",
        ),
        pytest.param(b"\xff", "Malformed UTF-8 characters", id="not UTF-8"),
    ],
)
def test_says_what_is_wrong_with_a_file_it_cannot_use(
    path: Path, contents: str | bytes, problem: str
) -> None:
    if isinstance(contents, bytes):
        path.write_bytes(contents)
    else:
        path.write_text(contents, encoding="utf-8")
    file = TrapFile(path)

    assert file.load() is None
    assert problem in (file.problem() or "")


def test_refuses_a_file_larger_than_a_trap_file_can_be(path: Path) -> None:
    path.write_text(" " * (TrapFile.MAX_BYTES + 1), encoding="utf-8")

    assert TrapFile(path).problem() == "larger than 1048576 bytes"


def test_refuses_a_directory_in_place_of_the_file(path: Path) -> None:
    path.mkdir()

    assert TrapFile(path).problem() == "cannot be read"


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes on this platform")
def test_refuses_a_named_pipe_in_place_of_the_file_without_blocking(path: Path) -> None:
    # open() on a FIFO with no writer would block the request for good.
    os.mkfifo(path)

    assert TrapFile(path).load() is None
    assert TrapFile(path).problem() == "cannot be read"


def test_says_a_file_it_may_not_open_cannot_be_read(
    path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    TrapFile(path).write(TRAPS)

    def refuse(*args: object, **kwargs: object) -> None:
        raise PermissionError(path)

    monkeypatch.setattr("builtins.open", refuse)

    assert TrapFile(path).problem() == "cannot be read"


def test_reads_the_file_once_while_it_stays_the_same(path: Path) -> None:
    file = TrapFile(path)
    file.write(TRAPS)
    first = file.load()

    # Another instance reads for itself: nothing is shared between them.
    other = TrapFile(path).load()
    assert first is not None
    assert file.load() is first
    assert other is not first
    assert other is not None
    assert other.traps == first.traps


def test_writes_through_a_symbolic_link_to_its_directory(tmp_path: Path) -> None:
    (tmp_path / "real").mkdir()
    (tmp_path / "current").symlink_to(tmp_path / "real")
    file = TrapFile(str(tmp_path / "current" / "shieldon-honeypot.json"))
    file.write(TRAPS)
    loaded = file.load()

    assert loaded is not None
    assert loaded.traps == TRAPS.traps
    assert (tmp_path / "real" / "shieldon-honeypot.json").is_file()


def test_writes_to_a_path_relative_to_the_working_directory(
    path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(path.parent)
    file = TrapFile("shieldon-honeypot.json")
    file.write(TRAPS)
    loaded = file.load()

    assert loaded is not None
    assert loaded.traps == TRAPS.traps
    assert path.is_file()


def test_notices_a_file_edited_in_place_even_with_its_size_and_modification_time_kept(
    path: Path,
) -> None:
    file = TrapFile(path)
    file.write(TRAPS)
    first = file.load()
    times = path.stat()
    # The change time moves on with the edit.
    time.sleep(1)

    with path.open("r+", encoding="utf-8") as handle:
        handle.write(path.read_text(encoding="utf-8").replace("7f3a9c2e", "7f3a9c2f"))
    os.utime(path, ns=(times.st_atime_ns, times.st_mtime_ns))
    loaded = file.load()

    assert loaded is not first
    assert loaded is not None
    assert loaded.has("/checkout/paypal/capture/7f3a9c2f")


def test_reads_a_new_file_at_once(path: Path) -> None:
    file = TrapFile(path)
    file.write(TRAPS)
    before = file.load()

    # Written by another process: renamed into place, so a new inode.
    other = TrapSet(
        [Trap("/internal/invoices/export/3e9a1c77", "invoice", "invoicesExport")],
        datetime(2026, 12, 14, 8, tzinfo=UTC),
    )
    fresh = path.with_name(path.name + ".new")
    fresh.write_text(other.to_json(), encoding="utf-8")
    fresh.replace(path)
    loaded = file.load()

    assert loaded is not before
    assert loaded is not None
    assert loaded.traps == other.traps

    path.unlink()

    assert file.load() is None
    assert file.problem() == "missing"


@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0, reason="root writes anywhere")
def test_fails_to_write_where_it_cannot(path: Path) -> None:
    path.parent.chmod(0o555)

    try:
        with pytest.raises(RuntimeError, match="the directory is not writable"):
            TrapFile(path).write(TRAPS)
        assert not path.exists()
    finally:
        path.parent.chmod(0o755)


def test_fails_to_write_over_a_directory(path: Path) -> None:
    path.mkdir()

    with pytest.raises(RuntimeError, match="it is a directory"):
        TrapFile(path).write(TRAPS)
    assert [entry.name for entry in path.parent.iterdir()] == ["shieldon-honeypot.json"]


def test_leaves_no_temporary_file_when_the_rename_fails(
    path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(source: str, target: str) -> None:
        raise PermissionError(source)

    monkeypatch.setattr(os, "replace", refuse)

    with pytest.raises(
        RuntimeError, match=r"^Cannot write the trap file .*shieldon-honeypot\.json\.$"
    ):
        TrapFile(path).write(TRAPS)
    assert list(path.parent.iterdir()) == []
