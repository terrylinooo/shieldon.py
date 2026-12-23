"""Every exception with fields of its own survives pickling with them.

A framework integration may carry one across a process boundary
(multiprocessing, a task queue), which pickles it. An exception is pickled
from its ``args``, the message alone, unless it says otherwise.
"""

import pickle

import pytest

from shieldon.alerts.alert_failed import AlertFailed
from shieldon.alerts.invalid_alert_setting import InvalidAlertSetting
from shieldon.branding.invalid_logo import InvalidLogo
from shieldon.components.invalid_component import InvalidComponent
from shieldon.config.config_error import ConfigError
from shieldon.edge.edge_sync_failed import EdgeSyncFailed
from shieldon.edge.invalid_edge_setting import InvalidEdgeSetting
from shieldon.enums.logo_problem import LogoProblem
from shieldon.enums.order_problem import OrderProblem
from shieldon.http_client.errors import ResponseTooLarge
from shieldon.pipeline.order_finding import OrderFinding
from shieldon.pipeline.pipeline_refused import PipelineRefused
from shieldon.probes.invalid_probe_pattern import InvalidProbePattern
from shieldon.settings.invalid_setting import InvalidSetting
from shieldon.settings.unreadable_secret import UnreadableSecret

FINDINGS = (
    OrderFinding(OrderProblem.ALLOW_AFTER_FILTER, "ip", "frequency"),
    OrderFinding(OrderProblem.ALLOW_LIST_SHADOWED),
)


@pytest.mark.parametrize(
    ("error", "fields"),
    [
        pytest.param(PipelineRefused(FINDINGS), {"findings": FINDINGS}, id="PipelineRefused"),
        pytest.param(
            InvalidComponent("No.", "conditions.0.value"),
            {"field": "conditions.0.value"},
            id="InvalidComponent",
        ),
        pytest.param(
            InvalidLogo(LogoProblem.UNSAFE_SVG, "No."),
            {"problem": LogoProblem.UNSAFE_SVG},
            id="InvalidLogo",
        ),
        pytest.param(
            EdgeSyncFailed.unreachable("Cloudflare", "network error"),
            {"provider": "Cloudflare"},
            id="EdgeSyncFailed",
        ),
        pytest.param(
            AlertFailed.unreachable("Slack", "network error"),
            {"channel": "Slack"},
            id="AlertFailed",
        ),
        pytest.param(ResponseTooLarge(1024), {"limit": 1024}, id="ResponseTooLarge"),
        pytest.param(InvalidEdgeSetting("No.", "max_entries"), {"key": "max_entries"}, id="edge"),
        pytest.param(InvalidAlertSetting("No.", "window"), {"key": "window"}, id="alert"),
        pytest.param(InvalidSetting("No.", "a.b"), {"key": "a.b"}, id="InvalidSetting"),
        pytest.param(ConfigError("No.", "database.path"), {"key": "database.path"}, id="config"),
        pytest.param(UnreadableSecret.no_box("a.b"), {"key": "a.b"}, id="UnreadableSecret"),
        pytest.param(
            InvalidProbePattern("No.", in_exceptions=True),
            {"in_exceptions": True},
            id="InvalidProbePattern",
        ),
    ],
)
def test_survives_pickling_with_its_message_and_fields(
    error: Exception, fields: dict[str, object]
) -> None:
    copy = pickle.loads(pickle.dumps(error))  # noqa: S301 -- our own bytes

    assert type(copy) is type(error)
    assert str(copy) == str(error)
    assert copy.args == error.args

    for name, value in fields.items():
        assert getattr(copy, name) == value
