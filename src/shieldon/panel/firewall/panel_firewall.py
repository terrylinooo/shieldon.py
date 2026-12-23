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
from shieldon.panel.firewall.panel_settings import PanelSettings
from shieldon.panel.firewall.pipeline_catalog import PipelineCatalog


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class PanelFirewall:
    """The firewall's stores and setup, as the panel's pages read them.

    ``Panel`` makes it from ``PanelOptions``: the rules, the log, the
    settings in force, the edge's state and setup, the edge networks'
    published ranges, the components built in the panel, and the
    pipeline's catalogue. The panel only reads them in this stage.
    """

    rules: RuleRepository
    logs: LogRepository
    settings: PanelSettings
    edge_state: EdgeStateRepository
    edge: EdgeSetup
    edge_status: EdgeStatus
    edge_ranges: EdgeRangesSource
    components: ComponentRepository
    catalog: PipelineCatalog
