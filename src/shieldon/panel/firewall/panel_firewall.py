"""The firewall's stores and setup, as the panel's pages read them."""

from dataclasses import dataclass
from typing import final

from shieldon.contracts.component_repository import ComponentRepository
from shieldon.contracts.edge_state_repository import EdgeStateRepository
from shieldon.contracts.log_repository import LogRepository
from shieldon.contracts.rule_repository import RuleRepository
from shieldon.panel.firewall.edge_ranges_source import EdgeRangesSource
from shieldon.panel.firewall.edge_setup import EdgeSetup
from shieldon.panel.firewall.edge_status import EdgeStatus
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
    own: ``runs_firewall`` says which) with its catalogue. The panel only
    reads them in this stage.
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
    runs_firewall: bool = False
