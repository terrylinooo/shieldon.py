"""An admin panel for the tests: the contract's seed, a frozen clock, fast hashes, a fake edge.

``make_panel()`` loads every section of ``seed.json`` this port serves so
far, as the contract README's "The seed" says a port loads it: the
accounts and the two-factor policy, the rules, the log, the audit log,
the stored settings (credentials sealed) with the pipeline's, the edge's
last sync, the components, and the fake Cloudflare list the network
checks and the provider test read.
"""

import json
from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any, Final

from tests.fakes.fake_cloudflare import FakeCloudflare
from tests.fakes.fake_resolver import FakeResolver
from tests.fakes.recording_audit import RecordingAudit

from shieldon.access.permissions import Permissions
from shieldon.auth.recovery_codes import RecoveryCodes
from shieldon.clock.frozen_clock import FrozenClock
from shieldon.clock.timestamp import Timestamp
from shieldon.components.component import Component
from shieldon.contracts.app_routes import AppRoutes
from shieldon.contracts.component_repository import ComponentRepository
from shieldon.contracts.edge_state_repository import EdgeStateRepository
from shieldon.contracts.log_repository import LogRepository
from shieldon.contracts.rule_repository import RuleRepository
from shieldon.contracts.settings_repository import SettingsRepository
from shieldon.edge.edge_response import EdgeResponse
from shieldon.edge.edge_sync_result import EdgeSyncResult
from shieldon.enums.action import Action
from shieldon.enums.audit_actor_type import AuditActorType
from shieldon.enums.audit_event import AuditEvent
from shieldon.enums.reason import Reason
from shieldon.enums.role import Role
from shieldon.enums.rule_type import RuleType
from shieldon.http.edge_ranges import EdgeRanges
from shieldon.inspection.stage import Stage
from shieldon.logs.log_entry import LogEntry
from shieldon.panel.accounts.account import Account
from shieldon.panel.accounts.account_store import AccountStore
from shieldon.panel.accounts.in_memory_account_store import InMemoryAccountStore
from shieldon.panel.accounts.new_account import NewAccount
from shieldon.panel.accounts.two_factor_record import TwoFactorRecord
from shieldon.panel.audit.audit_record import AuditActor, AuditRecord
from shieldon.panel.audit.panel_audit import AuditLog
from shieldon.panel.auth.in_memory_two_factor_policy_store import InMemoryTwoFactorPolicyStore
from shieldon.panel.auth.panel_secret_box import PanelSecretBox
from shieldon.panel.auth.password_hasher import PasswordHasher
from shieldon.panel.firewall.edge_ranges_source import InMemoryEdgeRanges
from shieldon.panel.options import PanelOptions
from shieldon.panel.panel import Panel
from shieldon.pipeline.pipeline_catalog import DEFAULT_STAGES, PipelineCatalog, StageMaker
from shieldon.pipeline.running_pipeline import RunningPipeline
from shieldon.pipeline.stage_context import StageServices
from shieldon.rules.rule import Rule
from shieldon.settings.default_settings import DEFAULT_SETTINGS
from shieldon.settings.settings_loader import SettingsLoader, layered
from shieldon.settings.settings_schema import SettingsSchema
from shieldon.storage.in_memory_component_repository import InMemoryComponentRepository
from shieldon.storage.in_memory_counter_store import InMemoryCounterStore
from shieldon.storage.in_memory_edge_state_repository import InMemoryEdgeStateRepository
from shieldon.storage.in_memory_log_repository import InMemoryLogRepository
from shieldon.storage.in_memory_rule_repository import InMemoryRuleRepository
from shieldon.storage.in_memory_settings_repository import InMemorySettingsRepository

ROOT: Final = Path(__file__).resolve().parent.parent.parent
CONTRACT: Final = ROOT / "contracts" / "panel"
SEED: Final[dict[str, Any]] = json.loads((CONTRACT / "seed.json").read_text(encoding="utf-8"))
NOW: Final = Timestamp.of(datetime.fromisoformat(SEED["now"]))
SECRET_KEY: Final = "test-secret-key-0123456789-abcdefghijklmnop"  # noqa: S105
# Few rounds, so a test hashes in no time; the hasher's own tests use the default.
FAST_HASHER: Final = PasswordHasher(iterations=1000)


def timestamp(value: str | None) -> int | None:
    return None if value is None else Timestamp.of(datetime.fromisoformat(value))


def moment(value: str | None) -> datetime | None:
    return None if value is None else datetime.fromisoformat(value)


def seed_rules(store: RuleRepository) -> None:
    """The seed's allows and bans, as given."""
    for rule in SEED["rules"]:
        store.save(
            Rule(
                rule["ip"],
                RuleType(rule["type"]),
                Reason(rule["reason"]),
                datetime.fromisoformat(rule["created_at"]),
                moment(rule["expires_at"]),
                rule["attempts"],
                moment(rule["last_attempt_at"]),
            )
        )


def seed_logs(store: LogRepository) -> None:
    """The seed's 360 log entries, oldest first: their ids are 1 to 360."""
    for entry in SEED["logs"]:
        store.append(
            LogEntry(
                entry["ip"],
                Action(entry["action"]),
                None if entry["reason"] is None else Reason(entry["reason"]),
                datetime.fromisoformat(entry["occurred_at"]),
                entry["detail"],
                entry["method"],
                entry["path"],
                entry["user_agent"],
            )
        )


def seed_audit(log: AuditLog) -> None:
    """The seed's 27 audit entries, in order: the next is 28."""
    for entry in SEED["audit"]:
        actor = entry["actor"]
        log.record(
            AuditRecord(
                event=AuditEvent(entry["event"]),
                actor=AuditActor(AuditActorType(actor["type"]), actor["id"], actor["name"]),
                target=entry["target"],
                ip=entry["ip"],
                user_agent=entry["user_agent"],
                at=timestamp(entry["created_at"]) or 0,
                before=entry["before"],
                after=entry["after"],
            )
        )


def seed_settings(store: SettingsRepository, secret_key: str = SECRET_KEY) -> None:
    """The seed's stored settings, as ``PUT /api/settings`` stores them, and the pipeline's."""
    box = PanelSecretBox(secret_key)
    schema = SettingsSchema.defaults()
    values = {
        key: box.seal(value) if schema.setting(key).type.value == "secret" else value
        for key, value in SEED["settings"].items()
    }
    pipeline = SEED["pipeline"]
    values |= {
        "pipeline.order": pipeline["order"],
        "pipeline.enabled": pipeline["enabled"],
        "pipeline.disabled": pipeline["disabled"],
    }
    store.put(values)


def seed_edge(state: EdgeStateRepository) -> None:
    """The edge's last sync of each provider, with what it held after it."""
    for sync in SEED["edge"]["syncs"]:
        state.record(
            EdgeSyncResult(
                sync["name"],
                sync["provider"],
                False,
                added=sync["added"],
                removed=sync["removed"],
                unchanged=sync["unchanged"],
                excluded=sync["excluded"],
                over_cap=sync["over_cap"],
                duplicates=sync["duplicates"],
                error=sync["error"],
                held=sync["held"],
            ),
            datetime.fromisoformat(sync["synced_at"]),
        )


def seed_components(store: ComponentRepository) -> None:
    """The seed's two components, by id: the next is 3."""
    for component in SEED["components"]:
        added = store.add(Component.from_dict(component))
        assert added.id == component["id"]


def fake_cloudflare() -> FakeCloudflare:
    """The fake Cloudflare Lists API, holding the seed's ``edge.cloudflare.items``."""
    cloudflare = FakeCloudflare()
    cloudflare.seed(SEED["edge"]["cloudflare"]["items"])

    return cloudflare


class FakeNetwork:
    """The fake network of the cases: Cloudflare's Lists API and the published range lists.

    As the contract README's "Replaying the cases" says: Cloudflare's
    published list answers ``edge.published_ranges.cloudflare``, and
    AWS's (``aws`` null) answers 503.
    """

    def __init__(self, cloudflare: FakeCloudflare) -> None:
        self.cloudflare = cloudflare

    def send(
        self,
        provider: str,
        method: str,
        url: str,
        headers: Mapping[str, str] | None = None,
        body: str = "",
    ) -> EdgeResponse:
        for edge, source in EdgeRanges.SOURCES.items():
            if url == source:
                published = SEED["edge"]["published_ranges"].get(edge)

                if published is None:
                    return EdgeResponse(503, "Service Unavailable")

                return EdgeResponse(200, json.dumps({"success": True, "result": published}))

        return self.cloudflare.send(provider, method, url, headers, body)


def seed_accounts(
    store: AccountStore, hasher: PasswordHasher = FAST_HASHER, secret_key: str = SECRET_KEY
) -> None:
    """The seed's five accounts, with their ids, roles, times and second factors.

    As the README says a port loads them: the passwords hashed, the TOTP
    secrets sealed with the panel's box (its secret key), the recovery
    codes hashed.
    """
    box = PanelSecretBox(secret_key)

    for user in SEED["users"]:
        role = Role(user["role"])
        chosen = None if user["permissions"] is None else Permissions.of(user["permissions"])
        created = timestamp(user["created_at"]) or 0
        account_id = store.insert(
            NewAccount(
                username=user["username"],
                name=user["name"],
                password=hasher.hash(user["password"]),
                role=role,
                permissions=role.grant(chosen),
            ),
            created,
        )
        assert account_id == user["id"]

        if user["two_factor"] is not None:
            store.set_two_factor(
                account_id,
                TwoFactorRecord(
                    secret=box.seal(user["two_factor"]["secret"]),
                    confirmed_at=timestamp(user["two_factor"]["confirmed_at"]),
                    recovery=tuple(RecoveryCodes.hash_all(user["two_factor"]["recovery_codes"])),
                ),
                created,
            )

        if user["last_login_at"] is not None:
            store.record_login(
                account_id, timestamp(user["last_login_at"]) or 0, user["last_login_ip"]
            )


def password_of(username: str) -> str:
    return str(next(user["password"] for user in SEED["users"] if user["username"] == username))


def running_pipeline(
    settings: SettingsRepository,
    components: ComponentRepository,
    rules: RuleRepository,
    clock: FrozenClock,
    *,
    static: Mapping[str, object] | None = None,
    schema: SettingsSchema | None = None,
    stages: Sequence[str | type | Stage] = DEFAULT_STAGES,
    factories: Mapping[str, StageMaker | Stage] | None = None,
    routes: AppRoutes | None = None,
) -> RunningPipeline:
    """The firewall's pipeline on these stores, as ``build()`` makes it: what the panel is given."""
    return RunningPipeline(
        PipelineCatalog(stages, components, factories),
        SettingsLoader(layered(DEFAULT_SETTINGS, static or {}), settings, schema),
        StageServices(
            rules=rules,
            counters=InMemoryCounterStore(clock),
            clock=clock,
            resolver=FakeResolver(),
            routes=routes,
        ),
    )


def make_panel(**options: Any) -> tuple[Panel, FrozenClock]:
    """A panel on the seed's accounts, at the seed's ``now``, over plain HTTP.

    It is given the firewall's pipeline on the same stores (``running_pipeline()``),
    as ``build()`` gives it; ``pipeline=None`` leaves the panel to arrange
    the stages on its own.
    """
    clock = FrozenClock(NOW)
    accounts = options.pop("accounts", None)
    assets = options.pop("assets", None)

    if accounts is None:
        accounts = InMemoryAccountStore()
        seed_accounts(accounts)

    if "rules" not in options:
        options["rules"] = InMemoryRuleRepository(clock)
        seed_rules(options["rules"])

    if "logs" not in options:
        options["logs"] = InMemoryLogRepository()
        seed_logs(options["logs"])

    if "audit" not in options:
        options["audit"] = RecordingAudit()
        seed_audit(options["audit"])

    if "settings" not in options:
        options["settings"] = InMemorySettingsRepository()
        seed_settings(options["settings"])

    if "edge_state" not in options:
        options["edge_state"] = InMemoryEdgeStateRepository()
        seed_edge(options["edge_state"])

    if "components" not in options:
        options["components"] = InMemoryComponentRepository()
        seed_components(options["components"])

    if "pipeline" not in options:
        options["pipeline"] = running_pipeline(
            options["settings"],
            options["components"],
            options["rules"],
            clock,
            static=options.get("static_settings", {}),
            schema=options.get("schema"),
            stages=options.pop("stages", DEFAULT_STAGES),
            factories=options.pop("factories", None),
            routes=options.get("routes"),
        )

    options.setdefault("edge_http", FakeNetwork(fake_cloudflare()))
    options.setdefault("edge_ranges", InMemoryEdgeRanges())
    options.setdefault("secure_cookie", False)
    options.setdefault(
        "two_factor_policy",
        InMemoryTwoFactorPolicyStore([Role(role) for role in SEED["two_factor_policy"]]),
    )
    panel = Panel(
        PanelOptions(
            secret_key=SECRET_KEY, accounts=accounts, clock=clock, hasher=FAST_HASHER, **options
        ),
        assets,
    )

    return panel, clock


def signed_in(panel: Panel, username: str) -> str:
    """A session signed in as ``username``, as the sign-in leaves it: its cookie's id."""
    account = panel.accounts.find_by_username(username)
    assert isinstance(account, Account)
    session_id, session = panel.sessions.start()
    session = panel.auth.sign_in(session, account)
    panel.sessions.save(session_id, session)

    return session_id
