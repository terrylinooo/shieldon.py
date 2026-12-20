import tomllib
from pathlib import Path

import shieldon
from shieldon._version import version

ROOT = Path(__file__).resolve().parent.parent


def test_version_matches_pyproject() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]

    assert version() == project["version"]
    assert shieldon.__version__ == version()
