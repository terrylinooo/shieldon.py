"""The package version, as declared in pyproject.toml.

Major and minor numbers follow the PHP Shieldon 3.x release whose behaviour
the port matches; the patch number is this package's own.
"""

_VERSION = "3.0.0"


def version() -> str:
    """Return the package version, as declared in pyproject.toml."""
    return _VERSION
