"""The ComponentRepository contract, run against every store.

A test class inherits it and provides the fixture ``components`` (the
ComponentRepository) and ``broken(id)``, which stores a row that does not
fit under ``id``, as a row edited by hand.
"""

from collections.abc import Callable

import pytest

from shieldon.components.component import Component
from shieldon.components.invalid_component import InvalidComponent
from shieldon.contracts.component_repository import ComponentRepository


def sample(name: str = "Old admin paths", action: str = "deny") -> Component:
    return Component.from_dict(
        {
            "name": name,
            "description": "Nobody should ask for it.",
            "match": "any",
            "action": action,
            "conditions": [
                {"field": "path", "operator": "prefix", "value": "/old-admin"},
                {"field": "header", "operator": "present", "header": "Accept-Language"},
            ],
        }
    )


class ComponentRepositoryContract:
    def test_starts_empty(self, components: ComponentRepository) -> None:
        assert components.all() == []
        assert components.count() == 0
        assert components.find(1) is None
        assert components.survey() == ([], {})

    def test_numbers_each_component_added_and_reads_it_back(
        self, components: ComponentRepository
    ) -> None:
        first = components.add(sample())
        second = components.add(sample("Scripted logins", "challenge"))

        assert (first.id, second.id) == (1, 2)
        assert components.all() == [first, second]
        assert components.find(2) == second
        assert components.only([2, 9, 1, 2]) == [first, second]
        assert components.only([2]) == [second]
        assert components.only([]) == []
        assert components.count() == 2
        assert components.all()[0].to_dict() == sample().to_dict()

    def test_replaces_and_deletes_a_component_by_its_id(
        self, components: ComponentRepository
    ) -> None:
        added = components.add(sample())
        renamed = Component.from_dict({**sample("Renamed").to_dict()}, added.id)

        assert components.update(renamed)
        assert components.find(1) == renamed
        assert not components.update(sample())
        assert not components.update(renamed.with_id(9))
        assert components.delete(1)
        assert not components.delete(1)
        assert components.count() == 0

    def test_changes_its_version_with_every_change(self, components: ComponentRepository) -> None:
        empty = components.version()
        added = components.add(sample())
        one = components.version()

        assert one != empty
        assert components.version() == one

        components.update(Component.from_dict(sample("Renamed").to_dict(), added.id))

        assert components.version() not in {empty, one}

        components.delete(1)

        assert components.version() == empty

    def test_lists_a_row_that_does_not_fit_apart_and_refuses_to_build_it(
        self, components: ComponentRepository, broken: Callable[[int], None]
    ) -> None:
        good = components.add(sample())
        broken(2)

        found, why = components.survey()

        assert found == [good]
        assert list(why) == [2]
        assert why[2].startswith("Component 2 in the components")
        assert components.count() == 2

        with pytest.raises(InvalidComponent, match="Component 2"):
            components.all()

        with pytest.raises(InvalidComponent):
            components.find(2)

        assert components.delete(2)
        assert components.all() == [good]

    def test_refuses_a_bool_id_and_one_string_of_ids(self, components: ComponentRepository) -> None:
        with pytest.raises(TypeError):
            components.only([True])

        with pytest.raises(TypeError):
            components.only("12")  # type: ignore[arg-type]

        with pytest.raises(TypeError):
            components.delete(True)
