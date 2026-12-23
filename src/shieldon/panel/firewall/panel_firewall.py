"""The firewall's stores and setup, as the panel's pages read them."""

import threading
from dataclasses import dataclass, field
from typing import final

from shieldon.actions.update_settings import UpdateSettings
from shieldon.contracts.component_repository import ComponentRepository
from shieldon.contracts.edge_state_repository import EdgeStateRepository
from shieldon.contracts.event_dispatcher import EventDispatcherInterface
from shieldon.contracts.log_repository import LogRepository
from shieldon.contracts.rule_repository import RuleRepository
from shieldon.contracts.secret_box import SecretBox
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.panel.firewall.edge_ranges_source import EdgeRangesSource
from shieldon.panel.firewall.edge_setup import EdgeSetup
from shieldon.panel.firewall.edge_status import EdgeStatus
from shieldon.panel.firewall.settings_check import CAPTCHA_DRIVERS, SettingsCheck
from shieldon.pipeline.pipeline_catalog import PipelineCatalog
from shieldon.pipeline.running_pipeline import RunningPipeline
from shieldon.settings.settings_loader import SettingsLoader


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class PanelFirewall:
    """The firewall's stores and setup, as the panel's pages read them.

    ``Panel`` makes it from ``PanelOptions``: the rules, the log, the
    settings in force, the edge's state and setup, the edge networks'
    published ranges, the components built in the panel, and the
    pipeline (the firewall's ``RunningPipeline``, or one of the panel's
    own: ``runs_firewall`` says which) with its catalogue, and the box
    that seals the credentials stored. Every change the panel makes goes
    to these same stores, through Core's actions, so the firewall reads it
    on its next request.

    ``trusted_edge`` is the edge the firewall reads the client's address
    behind, if any; ``captcha_drivers`` the CAPTCHA drivers the site
    gives, the only ones ``captcha.driver`` may name.

    ``lock`` holds the changes to the pipeline one at a time in this
    process (PHP: a lock in the settings cache store, across servers).
    """

    rules: RuleRepository
    logs: LogRepository
    settings: SettingsLoader
    edge_state: EdgeStateRepository
    edge: EdgeSetup
    edge_status: EdgeStatus
    edge_ranges: EdgeRangesSource
    components: ComponentRepository
    catalog: PipelineCatalog
    pipeline: RunningPipeline
    secret_box: SecretBox
    runs_firewall: bool = False
    trusted_edge: TrustedEdge | None = None
    captcha_drivers: tuple[str, ...] = CAPTCHA_DRIVERS
    lock: threading.Lock = field(default_factory=threading.Lock, compare=False)

    def update_settings(self, events: EventDispatcherInterface | None = None) -> UpdateSettings:
        """Core's UpdateSettings on the firewall's stored settings, checked as PHP's is bound.

        Over the configuration the firewall reads, with the schema it reads
        them by; credentials sealed with ``secret_box``; ``events`` told of
        each change.
        """
        loader = self.settings

        return UpdateSettings(
            loader.repository,
            loader.schema,
            loader.static(),
            events,
            check=SettingsCheck(self.edge, self.pipeline, self.captcha_drivers),
            secrets=self.secret_box,
        )
