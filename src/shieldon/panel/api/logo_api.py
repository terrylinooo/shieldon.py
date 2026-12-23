"""The Settings page's logo: uploaded in place of Shieldon's, or taken away."""

import email.parser
import email.policy
from typing import Final, final

from shieldon.branding.invalid_logo import InvalidLogo
from shieldon.branding.logo import Logo
from shieldon.clock.timestamp import Timestamp
from shieldon.contracts.clock import Clock
from shieldon.enums.audit_event import AuditEvent
from shieldon.enums.logo_problem import LogoProblem
from shieldon.panel.api.validation import Invalid
from shieldon.panel.audit.audit_record import AuditActor
from shieldon.panel.audit.auditor import Auditor
from shieldon.panel.call import PanelCall
from shieldon.panel.logo.logo_store import LogoStore
from shieldon.panel.logo.panel_logo import PanelLogo
from shieldon.panel.request import PanelRequest
from shieldon.panel.response import PanelResponse

# What a refused logo says, by problem (PHP: lang/en/panel.php's logo_*).
MESSAGES: Final = {
    LogoProblem.TOO_LARGE: f"The logo must be at most {Logo.MAX_BYTES // 1024} KB.",
    LogoProblem.UNSUPPORTED: "The logo must be a PNG, JPEG, WebP or SVG image.",
    LogoProblem.UNSAFE_SVG: (
        "The SVG logo must not contain scripts, event handlers, declarations or embedded documents."
    ),
}


@final
class LogoApi:
    """``POST /api/logo`` and ``DELETE /api/logo`` (PHP: LogoController's store and destroy).

    The upload is ``multipart/form-data`` with the file under ``logo``,
    judged by its content (``Logo.from_bytes()``); a refusal answers 422
    under ``logo``. Both answer the logo the panel shows now
    (``LogoState``), and both go into the audit log.
    """

    __slots__ = ("_audit", "_clock", "_logo", "_store")

    def __init__(self, store: LogoStore, logo: PanelLogo, clock: Clock, audit: Auditor) -> None:
        self._store = store
        self._logo = logo
        self._clock = clock
        self._audit = audit

    def upload(self, call: PanelCall) -> PanelResponse:
        data = uploaded(call.request, "logo")

        try:
            logo = Logo.from_bytes(data)
        except InvalidLogo as error:
            raise Invalid.one("logo", MESSAGES[error.problem]) from error

        self._store.put(logo, Timestamp.of(self._clock.now()))
        self._audit.record(
            call,
            AuditEvent.LOGO_UPDATED,
            AuditActor.account(call.account()),
            after={"format": logo.format.value, "bytes": len(logo.bytes)},
        )

        return PanelResponse.json(200, self._logo.state())

    def delete(self, call: PanelCall) -> PanelResponse:
        self._store.forget()
        self._audit.record(call, AuditEvent.LOGO_DELETED, AuditActor.account(call.account()))

        return PanelResponse.json(200, self._logo.state())


def uploaded(request: PanelRequest, name: str) -> bytes:
    """The file sent under ``name`` in a ``multipart/form-data`` body; Invalid when there is none.

    Laravel's ``required|file``: nothing under the name is "required", a
    plain field (no file name) "must be a file".
    """
    content_type = request.header("content-type") or ""

    if content_type.split(";", 1)[0].strip().lower() != "multipart/form-data":
        raise Invalid.one(name, f"The {name} field is required.")

    head = f"Content-Type: {content_type}\r\n\r\n".encode("latin-1", "replace")
    message = email.parser.BytesParser(policy=email.policy.HTTP).parsebytes(head + request.body)
    found = False

    for part in message.iter_parts() if message.is_multipart() else ():
        if part.get_param("name", header="content-disposition") != name:
            continue

        found = True
        payload = part.get_payload(decode=True)

        if part.get_filename() is not None and isinstance(payload, bytes) and payload:
            return payload

    raise Invalid.one(name, f"The {name} field {'must be a file' if found else 'is required'}.")
