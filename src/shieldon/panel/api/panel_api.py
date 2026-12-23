"""The panel's own pages: the audit log, the users, the settings and their change, the system."""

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
from shieldon.panel.api.validation import Invalid, body, items, validate
from shieldon.panel.audit.audit_query import AuditQuery
from shieldon.panel.audit.audit_record import AuditActor
from shieldon.panel.audit.auditor import Auditor
from shieldon.panel.audit.panel_audit import AuditLog
from shieldon.panel.auth.panel_auth import PanelAuth
from shieldon.panel.auth.two_factor_policy import TwoFactorPolicy
from shieldon.panel.call import PanelCall
from shieldon.panel.firewall.edge_setup import DRIVERS
from shieldon.panel.firewall.edge_syncs import EdgeSyncs
from shieldon.panel.firewall.panel_firewall import PanelFirewall
from shieldon.panel.response import PanelResponse
from shieldon.panel.system.system_report import SystemReport
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.settings.invalid_setting import InvalidSetting
from shieldon.settings.settings import Settings

# The most entries a page of the audit log holds.
MAX_PER_PAGE: Final = 100


@final
class PanelApi:
    """``GET /api/audit``, ``/api/users``, ``/api/settings``, ``/api/system``, the network checks.

    PHP: AuditController, UserController::index, SettingsController,
    SystemController.
    """

    __slots__ = (
        "_accounts",
        "_audit",
        "_auditor",
        "_auth",
        "_firewall",
        "_policy",
        "_syncs",
        "_system",
    )

    def __init__(
        self,
        firewall: PanelFirewall,
        accounts: Accounts,
        policy: TwoFactorPolicy,
        audit: AuditLog,
        system: SystemReport,
        auth: PanelAuth,
        auditor: Auditor,
        syncs: EdgeSyncs,
    ) -> None:
        self._firewall = firewall
        self._syncs = syncs
        self._auth = auth
        self._auditor = auditor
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
        return PanelResponse.json(200, self._settings(call, self._firewall.settings.load()))

    def update_settings(self, call: PanelCall) -> PanelResponse:
        """``PUT /api/settings {values, forget}``: one change, all of it applied or none.

        Through Core's UpdateSettings on the firewall's stored settings, so
        the firewall reads it on its next request. A refused value answers
        422 under the setting at fault, or under ``values`` when no one
        setting is. A credential needs ``edge_credentials:update`` and sudo
        mode too. The pipeline's order and switches change on the Rule
        components page only.
        """
        data = body(call.request)
        validate(data, {"values": ("present", "array"), "forget": ("present", "array")})
        given = data["values"]
        listed = data["forget"]
        values: dict[str, object] = (
            {str(key): value for key, value in given.items()}
            if isinstance(given, dict)
            else {str(index): value for index, value in enumerate(given)}
            if isinstance(given, list)
            else {}
        )
        forget_items = items(listed)

        for index, key in enumerate(forget_items):
            if not isinstance(key, str):
                raise Invalid.one(f"forget.{index}", f"The forget.{index} field must be a string.")

        forget = [str(key) for key in forget_items]
        schema = self._firewall.settings.schema

        for key in [*values, *forget]:
            if key.startswith("pipeline."):
                raise Invalid.one(
                    key,
                    "The order and switches of the pipeline change on the Rule components page.",
                )

        secrets = [
            key
            for key in [*values, *forget]
            if schema.has(key) and schema.setting(key).type is SettingType.SECRET
        ]

        if secrets:
            if call.actor is None or not call.actor.can("edge_credentials:update"):
                return answers.forbidden("edge_credentials:update")

            if not self._auth.confirmed(call.session):
                return answers.confirm()

        before = self._firewall.settings.load()

        try:
            after = self._firewall.update_settings(self._syncs)(values, forget)
        except ValueError as error:
            key = error.key if isinstance(error, InvalidSetting) else None
            raise Invalid.one(
                key if key is not None and schema.has(key) else "values", str(error)
            ) from error

        self._record_change(call, before, after, values, forget)

        return PanelResponse.json(200, self._settings(call, after))

    def _record_change(
        self,
        call: PanelCall,
        before: Settings,
        after: Settings,
        values: dict[str, object],
        forget: list[str],
    ) -> None:
        """The settings that changed, before and after; the credentials by key only."""
        schema = self._firewall.settings.schema
        old: dict[str, object] = {}
        new: dict[str, object] = {}
        credentials: dict[str, list[str]] = {"set": [], "cleared": [], "forgotten": []}

        # UpdateSettings refused any key the schema does not have.
        for key in dict.fromkeys([*values, *forget]):
            if schema.setting(key).type is SettingType.SECRET:
                kind = (
                    "forgotten"
                    if key in forget
                    else "cleared"
                    if values[key] is None or values[key] == ""
                    else "set"
                )
                credentials[kind].append(key)
                continue

            if before.get(key) != after.get(key) or before.is_stored(key) != after.is_stored(key):
                old[key] = before.get(key)
                new[key] = after.get(key)

        actor = AuditActor.account(call.account())

        if new:
            self._auditor.record(
                call, AuditEvent.SETTINGS_UPDATED, actor, ", ".join(new), before=old, after=new
            )

        changed = [*credentials["set"], *credentials["cleared"], *credentials["forgotten"]]

        if changed:
            self._auditor.record(
                call,
                AuditEvent.CREDENTIALS_UPDATED,
                actor,
                ", ".join(changed),
                after={kind: keys for kind, keys in credentials.items() if keys},
            )

    def _settings(self, call: PanelCall, settings: Settings) -> dict[str, object]:
        """Every setting but the pipeline's, with its value in force and the configuration's."""
        panel = self._firewall.settings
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

        return {"settings": listed}

    def system(self, call: PanelCall) -> PanelResponse:
        """How the install is set up and whether it is healthy, without network calls."""
        return PanelResponse.json(200, self._system.to_json())

    def network_checks(self, call: PanelCall) -> PanelResponse:
        """The same, each edge firewall asked for its list."""
        return PanelResponse.json(200, self._system.to_json(network=True))

    def _choices(self, key: str, choices: list[str], settings: Settings) -> list[str]:
        """What a setting offers: the CAPTCHA drivers, the probe groups it switches, its own."""
        if key == "captcha.driver":
            return list(self._firewall.captcha_drivers)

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
