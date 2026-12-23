"""Serve the admin panel on the contract's seed, for the screenshot harness. Development only.

The contract README's "A port's screenshots": the panel at ``/shieldon``
on ``127.0.0.1``, ``seed.json`` freshly loaded as the case replay loads it
(tests/fakes/panels.py: the accounts and the two-factor policy, the rules,
the log, the audit log, the stored settings, the edge's last sync and a
fake Cloudflare), the clock frozen at the seed's ``now``, CSRF checks on.
Run it from the repository's root, then the harness against it::

    uv run python -m scripts.panel_dev_server --port 8765 &
    node scripts/panel-screenshots.mjs --base-url http://127.0.0.1:8765 \\
        --pages Login,Account,Dashboard --out shots/port

(``scripts/panel-screenshots.sh`` does both.) The harness signs in as
``ada`` once, then checks the sign-in the server recorded from the newest
entry of ``GET /api/audit``, which the panel answers from its audit log.
Nothing here ships in the package.
"""

import argparse
import sys
from wsgiref.simple_server import WSGIRequestHandler, make_server

from tests.fakes.panels import make_panel

from shieldon.panel.wsgi import WsgiPanel


class _QuietHandler(WSGIRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=8765)
    options = parser.parse_args(argv)
    app = WsgiPanel(make_panel()[0])

    # The loopback address: the harness's browser is the seed's client, 127.0.0.1.
    with make_server("127.0.0.1", options.port, app, handler_class=_QuietHandler) as server:
        sys.stdout.write(f"The seeded panel is at http://127.0.0.1:{options.port}/shieldon/login\n")
        sys.stdout.flush()
        server.serve_forever()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
