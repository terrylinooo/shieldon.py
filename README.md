# Shieldon for Python

**Work in progress.** This is a port of [Shieldon](https://github.com/terrylinooo/shieldon)
3.x Core, a web application firewall written in PHP, to Python. Nothing is
usable as a firewall yet: the foundations (addresses, clocks, DNS,
request parsing, permissions, TOTP) are ported, the inspection pipeline is not. See
[PORTING.md](PORTING.md) for the plan and the progress per PHP file.

- Python 3.12 or newer, no runtime dependencies (standard library only).
- Typed (`py.typed`), checked with `mypy --strict`.
- The core is synchronous; ASGI and WSGI middleware come last.

## Development

```bash
uv sync
scripts/check.sh                  # every gate: format, lint, types, architecture, tests at 100% coverage
UV_PYTHON=3.12 scripts/check.sh   # one entry of the CI matrix
```

## License

MIT. See [LICENSE](LICENSE).
