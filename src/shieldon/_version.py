"""Package version.

A placeholder module for stage 0: it gives the coverage gate something to
measure until the first ported module lands.
"""

_VERSION = "3.0.0.dev0"


def version() -> str:
    """Return the package version, as declared in pyproject.toml."""
    return _VERSION
