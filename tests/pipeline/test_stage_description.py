"""StageDescriptionTest.php: what every stage of the pipeline says it is."""

import pytest

from shieldon.enums.action import Action
from shieldon.enums.stage_kind import StageKind
from shieldon.inspection.described_stage import DescribedStage
from shieldon.inspection.rules.ip_rule import IpRule
from shieldon.inspection.stage_description import StageDescription
from shieldon.pipeline.builtin_stages import BuiltinStages
from shieldon.settings.settings_schema import SettingsSchema


@pytest.mark.parametrize("stage_class", BuiltinStages.CLASSES, ids=lambda c: c.__name__)
def test_describes_every_built_in_stage_with_its_own_id_kind_verdicts_cost_and_options(
    stage_class: type[DescribedStage],
) -> None:
    stage = stage_class.describe()
    filters = stage_class.__module__.startswith("shieldon.inspection.filters.")

    assert StageDescription.ID.fullmatch(stage.id)
    assert stage.described
    assert stage.kind is (StageKind.FILTER if filters else StageKind.RULE)
    assert stage.verdicts != ()
    assert stage.cost is not None
    assert stage.description != ""
    assert stage.settings != ()

    # Each prefix names settings there are.
    settings = list(SettingsSchema.defaults().all())
    for prefix in stage.settings:
        assert [key for key in settings if key.startswith(prefix)] != [], prefix


def test_gives_every_built_in_stage_an_id_of_its_own() -> None:
    ids = [stage_class.describe().id for stage_class in BuiltinStages.CLASSES]

    assert len(set(ids)) == len(ids)
    assert BuiltinStages.is_builtin(BuiltinStages.CLASSES[0])
    assert not BuiltinStages.is_builtin(object)
    assert not BuiltinStages.is_builtin("ip")


def test_describes_a_plain_stage_by_its_class() -> None:
    stage = StageDescription.for_class("App\\Firewall\\GeoRule")

    assert stage.id == "App\\Firewall\\GeoRule"
    assert stage.name == "GeoRule"
    assert not stage.described
    assert stage.kind is StageKind.CUSTOM
    assert not stage.blocks()
    assert StageDescription.short_name("Plain") == "Plain"


def test_describes_a_python_class_by_its_module_and_qualified_name() -> None:
    stage = StageDescription.for_class(IpRule)

    assert stage.id == "shieldon.inspection.rules.ip_rule.IpRule"
    assert stage.name == "IpRule"


def test_describes_a_class_defined_in_a_function_with_a_valid_id() -> None:
    def make() -> type:
        class Local:
            pass

        return Local

    stage = StageDescription.for_class(make())

    assert stage.id == (
        "tests.pipeline.test_stage_description."
        "test_describes_a_class_defined_in_a_function_with_a_valid_id._locals_.make._locals_.Local"
    )
    assert StageDescription.ANY_ID.fullmatch(stage.id) is not None
    assert stage.name == "Local"


def test_keeps_each_verdict_once_and_says_what_the_stage_can_do() -> None:
    stage = StageDescription("geo", "Countries", verdicts=[Action.DENY, Action.DENY, Action.QUEUE])

    assert stage.verdicts == (Action.DENY, Action.QUEUE)
    assert not stage.can(Action.ALLOW)
    assert stage.blocks()
    assert StageDescription("geo", "Countries", verdicts=[Action.CHALLENGE]).blocks()
    assert not StageDescription("geo", "Countries", verdicts=[Action.ALLOW]).blocks()


def test_falls_back_to_its_own_name_and_description_where_a_language_has_none() -> None:
    stage = StageDescription(
        "geo", "Countries", "Denies countries.", translations={"zh_TW": {"name": "國家"}}
    )

    assert stage.localized("zh_TW") == {"name": "國家", "description": "Denies countries."}
    assert stage.localized("ja") == {"name": "Countries", "description": "Denies countries."}


@pytest.mark.parametrize(
    ("stage_id", "name", "description", "message"),
    [
        pytest.param("geo rule", "Geo", "", "is not a stage id", id="an id with a space"),
        pytest.param("", "Geo", "", "is not a stage id", id="an empty id"),
        pytest.param("geo", " ", "", "needs a name", id="a blank name"),
        pytest.param("geo", "a" * 101, "", "needs a name", id="a long name"),
        pytest.param("geo", "Geo", "a" * 2001, "needs a name", id="a long description"),
    ],
)
def test_refuses_an_id_a_name_or_a_description_that_does_not_fit(
    stage_id: str, name: str, description: str, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        StageDescription(stage_id, name, description)


def test_compares_by_value_but_is_not_hashable() -> None:
    description, equal = (StageDescription("geo", "Geo") for _ in range(2))
    assert description == equal

    with pytest.raises(TypeError):
        hash(StageDescription("geo", "Geo"))
