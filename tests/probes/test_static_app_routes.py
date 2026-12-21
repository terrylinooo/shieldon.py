import pytest

from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.inspection.visitor import Visitor
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.invalid_probe_pattern import InvalidProbePattern
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.probes.static_app_routes import StaticAppRoutes


def test_says_which_path_of_the_apps_list_takes_a_visitors_path_compared_as_the_probes_are() -> (
    None
):
    routes = StaticAppRoutes(["/info.php", "/admin/", "**/status.json"])

    assert routes.answering(Visitor("192.0.2.1", path="/%69nfo.PHP")) == "/info.php"
    assert routes.answering(Visitor("192.0.2.1", path="/admin/backups")) == "/admin/"
    assert routes.answering(Visitor("192.0.2.1", path="/api/status.json")) == "**/status.json"
    assert routes.answering(Visitor("192.0.2.1", path="/.env")) is None


def test_lets_the_apps_paths_through_the_probes_stage() -> None:
    stage = ProbeRule(
        ProbeCatalogue(DefaultCatalogue.groups()), routes=StaticAppRoutes(["/info.php"])
    )

    assert stage.inspect(Visitor("192.0.2.1", path="/info.php")) is None
    assert stage.inspect(Visitor("192.0.2.1", path="/phpinfo.php")) is not None


def test_refuses_a_path_that_is_not_a_pattern() -> None:
    with pytest.raises(InvalidProbePattern, match="must start with"):
        StaticAppRoutes(["info.php"])


def test_refuses_one_string_where_a_list_of_paths_is_wanted() -> None:
    with pytest.raises(TypeError, match=r"^The app's paths must be a list, not one string\.$"):
        StaticAppRoutes("/admin")
