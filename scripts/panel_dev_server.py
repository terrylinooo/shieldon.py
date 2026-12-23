"""Serve the admin panel on the contract's seed, for the screenshot harness. Development only.

The contract README's "A port's screenshots": the panel at ``/shieldon``
on ``127.0.0.1``, ``seed.json`` freshly loaded (the accounts and the
two-factor policy, as the case replay loads them: tests/fakes/panels.py),
the clock frozen at the seed's ``now``, CSRF checks on. Run it from the
repository's root, then the harness against it::

    uv run python -m scripts.panel_dev_server --port 8765 &
    node scripts/panel-screenshots.mjs --base-url http://127.0.0.1:8765 \\
        --pages Login,Account --out shots/port

(``scripts/panel-screenshots.sh`` does both.) The harness signs in as
``ada`` once, then checks the sign-in the server recorded from the newest
entry of ``GET /api/audit``; the audit log is a later stage (P3), so this
server answers that one request itself, from the panel's audit records,
in the contract's ``AuditEntry`` form. Nothing here ships in the package.
"""

import argparse
import json
import sys
from collections.abc import Iterable
from typing import Final
from wsgiref.simple_server import WSGIRequestHandler, make_server
from wsgiref.types import StartResponse, WSGIEnvironment

from tests.fakes.panels import make_panel
from tests.fakes.recording_audit import RecordingAudit

from shieldon.panel.api.answers import timestamp
from shieldon.panel.wsgi import WsgiPanel

# The seed's audit log holds 27 entries: the next is 28.
FIRST_ID: Final = 28


class DevServer:
    """The panel's WSGI app on the seed, with ``GET /shieldon/api/audit`` from its records."""

    def __init__(self) -> None:
        self.audit = RecordingAudit()
        panel, _ = make_panel(audit=self.audit)
        self.app = WsgiPanel(panel)

    def __call__(self, environ: WSGIEnvironment, start_response: StartResponse) -> Iterable[bytes]:
        if environ.get("PATH_INFO") == "/shieldon/api/audit" and environ["REQUEST_METHOD"] == "GET":
            body = json.dumps(self.entries()).encode("utf-8")
            start_response(
                "200 OK",
                [("Content-Type", "application/json"), ("Content-Length", str(len(body)))],
            )

            return [body]

        return self.app(environ, start_response)

    def entries(self) -> dict[str, object]:
        """The panel's audit records, newest first, as ``listAudit`` will answer them."""
        data = [
            {
                "id": FIRST_ID + index,
                "actor": {
                    "type": record.actor.type.value,
                    "id": record.actor.id,
                    "name": record.actor.name,
                },
                "event": record.event.value,
                "resource": record.event.resource(),
                "target": record.target,
                "before": record.before,
                "after": record.after,
                "ip": record.ip,
                "user_agent": record.user_agent,
                "created_at": timestamp(record.at),
            }
            for index, record in enumerate(self.audit.records)
        ][::-1]

        return {
            "data": data,
            "meta": {"total": len(data), "page": 1, "per_page": 25, "last_page": 1},
        }


class _QuietHandler(WSGIRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=8765)
    options = parser.parse_args(argv)

    # The loopback address: the harness's browser is the seed's client, 127.0.0.1.
    with make_server("127.0.0.1", options.port, DevServer(), handler_class=_QuietHandler) as server:
        sys.stdout.write(f"The seeded panel is at http://127.0.0.1:{options.port}/shieldon/login\n")
        sys.stdout.flush()
        server.serve_forever()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
