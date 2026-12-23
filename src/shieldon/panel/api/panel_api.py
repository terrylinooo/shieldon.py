"""The panel's read-only pages of its own: the audit log, the users, the settings, the system."""

from datetime import datetime
from typing import Final, final

from shieldon.clock.timestamp import Timestamp
from shieldon.enums.access_resource import AccessResource
from shieldon.enums.audit_event import AuditEvent
from shieldon.enums.role import Role
from shieldon.enums.setting_type import SettingType
from shieldon.panel.accounts.accounts import Accounts
from shieldon.panel.api import answers
from shieldon.panel.api.query import MAX_PAGE, Field, checked, paging
from shieldon.panel.audit.audit_query import AuditQuery
from shieldon.panel.audit.panel_audit import AuditLog
from shieldon.panel.auth.two_factor_policy import TwoFactorPolicy
from shieldon.panel.call import PanelCall
from shieldon.panel.firewall.edge_setup import DRIVERS
from shieldon.panel.firewall.panel_firewall import PanelFirewall
from shieldon.panel.response import PanelResponse
from shieldon.panel.system.system_report import SystemReport
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.settings.settings import Settings

# The most entries a page of the audit log holds.
MAX_PER_PAGE: Final = 100
# The CAPTCHA drivers this port builds, as the PHP package names them.
CAPTCHA_DRIVERS: Final = ("image", "pow", "slider", "recaptcha", "recaptcha_v3", "turnstile")


@final
class PanelApi:
    """``GET /api/audit``, ``/api/users``, ``/api/settings``, ``/api/system``, the network checks.

    PHP: AuditController, UserController::index, SettingsController::show,
    SystemController. Read only: changing the users and the settings comes
    in a later stage.
    """

    __slots__ = ("_accounts", "_audit", "_firewall", "_policy", "_system")

    def __init__(
        self,
        firewall: PanelFirewall,
        accounts: Accounts,
        policy: TwoFactorPolicy,
        audit: AuditLog,
        system: SystemReport,
    ) -> None:
        self._firewall = firewall
        self._accounts = accounts
        self._policy = policy
        self._audit = audit
        self._system = system

    def audit(self, call: PanelCall) -> PanelResponse:
        """The audit log, newest first; ``actor`` matches part of the recorded name, in any case."""
        values = checked(
            call.request.query,
            {
                "actor": Field("string", max=191),
                "resource": Field("choice", choices=sorted({e.resource() for e in AuditEvent})),
                "event": Field("choice", choices=[event.value for event in AuditEvent]),
                "since": Field("date"),
                "until": Field("date"),
                "page": Field("integer", min=1, max=MAX_PAGE),
                "per_page": Field("integer", min=1, max=MAX_PER_PAGE),
            },
        )
        page, per_page = paging(values)
        query = AuditQuery(
            actor=str(values["actor"]).strip() if "actor" in values else None,
            resource=str(values["resource"]) if "resource" in values else None,
            event=str(values["event"]) if "event" in values else None,
            since=_timestamp(values.get("since")),
            until=_timestamp(values.get("until")),
            limit=per_page,
            offset=(page - 1) * per_page,
        )

        return PanelResponse.json(
            200,
            {
                "data": [answers.audit(entry) for entry in self._audit.query(query)],
                "meta": answers.paging(self._audit.count(query), page, per_page),
            },
        )

    def users(self, call: PanelCall) -> PanelResponse:
        """Every account, the permission matrix, the roles' presets and the two-factor policy."""
        return PanelResponse.json(
            200,
            {
                "data": [answers.account(account) for account in self._accounts.all()],
                "matrix": [
                    {
                        "resource": resource.value,
                        "actions": [action.value for action in resource.actions()],
                        "owner_only": resource is AccessResource.USERS,
                    }
                    for resource in AccessResource
                ],
                "roles": {role.value: role.grant().to_list() for role in Role},
                "policy": {
                    "roles": [role.value for role in self._policy.store.roles()],
                },
            },
        )

    def settings(self, call: PanelCall) -> PanelResponse:
        """The settings that can be changed at run time, each with its value and default."""
        panel = self._firewall.settings
        settings = panel.load()
        defaults = panel.defaults()
        credentials = call.actor is not None and call.actor.can("edge_credentials:view")
        listed: list[dict[str, object]] = []

        for key, setting in panel.schema.all().items():
            if key.startswith("pipeline."):
                continue

            if setting.type is SettingType.SECRET:
                if credentials:
                    listed.append(
                        {
                            "key": key,
                            "type": setting.type.value,
                            "min": None,
                            "max": None,
                            "choices": [],
                            "suggestions": [],
                            "value": None,
                            "default": None,
                            "stored": settings.is_stored(key),
                            "set": settings.get(key) is not None,
                            "default_set": defaults.get(key) is not None,
                            "stage": None,
                        }
                    )

                continue

            listed.append(
                {
                    "key": key,
                    "type": setting.type.value,
                    "min": setting.min,
                    "max": setting.max,
                    "choices": self._choices(key, list(setting.choices), settings),
                    "suggestions": list(DRIVERS) if key == "edge.drivers" else [],
                    "value": settings.get(key),
                    "default": defaults.get(key),
                    "stored": settings.is_stored(key),
                    "stage": self._firewall.catalog.stage_of(key),
                }
            )

        return PanelResponse.json(200, {"settings": listed})

    def system(self, call: PanelCall) -> PanelResponse:
        """How the install is set up and whether it is healthy, without network calls."""
        return PanelResponse.json(200, self._system.to_json())

    def network_checks(self, call: PanelCall) -> PanelResponse:
        """The same, each edge firewall asked for its list."""
        return PanelResponse.json(200, self._system.to_json(network=True))

    @staticmethod
    def _choices(key: str, choices: list[str], settings: Settings) -> list[str]:
        """What a setting offers: the CAPTCHA drivers, the probe groups it switches, its own."""
        if key == "captcha.driver":
            return list(CAPTCHA_DRIVERS)

        if key in {"probes.disabled_groups", "probes.enabled_groups"}:
            names = DefaultCatalogue.GROUPS
            on = key == "probes.enabled_groups"
            groups = [name for name in names if (name in DefaultCatalogue.OFF) is on]
            held = settings.get(key)
            extra = [name for name in held if name not in groups] if isinstance(held, list) else []

            return [*groups, *extra]

        return choices


def _timestamp(value: object) -> int | None:
    return Timestamp.of(value) if isinstance(value, datetime) else None
