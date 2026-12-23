"""Check that the built wheel and sdist ship the admin panel's frontend build.

The panel serves ``src/shieldon/panel/static`` (the committed Vite build)
from the installed package, so users never need Node. A change to
``.gitignore`` or the hatch settings could leave it out of the
distributions without any test noticing; this script fails then::

    uv build --out-dir dist
    uv run python scripts/check_dist.py dist

It checks that the wheel holds every file of the build (the manifest, each
file the manifest names, the favicons) and the ``shieldon`` console script,
and that the sdist holds the same files and no ``node_modules`` or
``coverage`` folder.
"""

import json
import sys
import tarfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "src" / "shieldon" / "panel" / "static"


def build_files() -> set[str]:
    """The build's files, relative to the static folder, as the repository holds them."""
    files = {path.relative_to(STATIC).as_posix() for path in STATIC.rglob("*") if path.is_file()}
    manifest = json.loads((STATIC / "manifest.json").read_text(encoding="utf-8"))

    for chunk in manifest.values():
        named = [chunk["file"], *chunk.get("css", []), *chunk.get("assets", [])]
        missing = sorted(set(named) - files)

        if missing:
            sys.exit(f"The manifest names files the build does not hold: {missing}")

    return files


def check_wheel(wheel: Path, files: set[str]) -> None:
    with zipfile.ZipFile(wheel) as archive:
        names = set(archive.namelist())
        entry_points = next(
            (archive.read(name).decode() for name in names if name.endswith("entry_points.txt")),
            "",
        )

    missing = sorted(f"shieldon/panel/static/{file}" for file in files)
    missing = [name for name in missing if name not in names]

    if missing:
        sys.exit(f"{wheel.name} lacks the panel's build: {missing}")

    if "shieldon = " not in entry_points:
        sys.exit(f"{wheel.name} has no shieldon console script.")


def check_sdist(sdist: Path, files: set[str]) -> None:
    with tarfile.open(sdist) as archive:
        names = {name.split("/", 1)[1] for name in archive.getnames() if "/" in name}

    missing = sorted(f"src/shieldon/panel/static/{file}" for file in files)
    missing = [name for name in missing if name not in names]

    if missing:
        sys.exit(f"{sdist.name} lacks the panel's build: {missing}")

    unwanted = sorted(name for name in names if "/node_modules/" in name or "/coverage/" in name)

    if unwanted:
        sys.exit(f"{sdist.name} holds what it should not: {unwanted[:5]}")


def main(dist: Path) -> None:
    files = build_files()
    wheels = sorted(dist.glob("shieldon-*.whl"))
    sdists = sorted(dist.glob("shieldon-*.tar.gz"))

    if len(wheels) != 1 or len(sdists) != 1:
        sys.exit(f"Expected one wheel and one sdist in {dist}.")

    check_wheel(wheels[0], files)
    check_sdist(sdists[0], files)
    sys.stdout.write(
        f"{wheels[0].name} and {sdists[0].name} ship the panel's {len(files)} built files.\n"
    )


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "dist"))
