# Changelog

All notable changes to this package are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the package
uses [Semantic Versioning](https://semver.org/). Major and minor numbers
track the PHP Shieldon 3.x release whose behaviour the port matches; patch
numbers are this package's own, so a Python-only fix ships as a patch
release.

## [Unreleased]

### Added

- Quality gates before any feature code: `scripts/check.sh` (ruff format,
  ruff lint, mypy --strict, an architecture test that allows only standard
  library imports, and pytest with a 100% line coverage gate), and a CI
  workflow running it on Python 3.12, 3.13 and 3.14.
- `PORTING.md`: conventions, the stage plan computed from the PHP dependency
  graph, the architecture rules to port, and a checklist of every PHP Core
  file. `tests/test_porting.py` checks the checklist against a snapshot of
  the PHP dependency graph (`scripts/php_deps.py`).
- Architecture rules beyond the PHP ones: every package has an
  `__init__.py`, no `random`, no dynamic imports, only the middleware
  imports the middleware, and `# pragma: no cover` only with a platform
  justification.
