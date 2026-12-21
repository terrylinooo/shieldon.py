import pytest

from shieldon.access.permissions import Permissions
from shieldon.enums.access_action import AccessAction
from shieldon.enums.access_resource import AccessResource
from shieldon.enums.role import Role


def test_lists_every_resource_and_action_of_the_matrix_in_order() -> None:
    assert Permissions.matrix() == [
        "dashboard:view",
        "rules:view", "rules:create", "rules:update", "rules:delete",
        "logs:view", "logs:export",
        "edge:view", "edge:create", "edge:update", "edge:delete", "edge:sync", "edge:test",
        "edge_credentials:view", "edge_credentials:update",
        "settings:view", "settings:update",
        "components:view", "components:create", "components:update", "components:delete",
        "users:view", "users:create", "users:update", "users:delete",
        "api_keys:view", "api_keys:create", "api_keys:update", "api_keys:delete",
        "audit:view",
        "approvals:view", "approvals:update",
        "system:view",
    ]  # fmt: skip
    assert Permissions.all().to_list() == Permissions.matrix()
    assert Permissions.none().to_list() == []


def test_keeps_a_set_in_matrix_order_without_duplicates() -> None:
    chosen = Permissions.of(["logs:view", "rules:create", "logs:view", "dashboard:view"])

    assert chosen.to_list() == ["dashboard:view", "rules:create", "logs:view"]
    assert chosen.has("logs:view")
    assert not chosen.has("logs:export")
    assert chosen.allows(AccessResource.RULES, AccessAction.CREATE)
    assert not chosen.allows(AccessResource.RULES, AccessAction.DELETE)
    assert chosen.equals(Permissions.of(["dashboard:view", "logs:view", "rules:create"]))
    assert not chosen.equals(Permissions.none())


@pytest.mark.parametrize(
    ("bad", "named"),
    [
        ("rules:sync", "rules:sync"),
        ("dashboard", "dashboard"),
        ("nothing:view", "nothing:view"),
        ("RULES:VIEW", "RULES:VIEW"),
        (42, "int"),
        (None, "null"),
    ],
)
def test_refuses_what_is_not_a_permission_or_drops_it_when_lenient(bad: object, named: str) -> None:
    with pytest.raises(ValueError, match=f'^"{named}" is not a permission'):
        Permissions.of(["rules:view", bad])

    assert Permissions.lenient(["rules:view", bad]).to_list() == ["rules:view"]


def test_compares_narrows_and_intersects_sets() -> None:
    operator = Role.OPERATOR.preset()
    viewer = Role.VIEWER.preset()

    assert operator.contains(viewer.without(AccessResource.RULES, AccessResource.EDGE))
    assert not viewer.contains(operator)
    assert operator.intersect(viewer).to_list() == [
        "dashboard:view", "rules:view", "logs:view", "edge:view", "edge_credentials:view",
        "settings:view", "components:view", "approvals:view",
    ]  # fmt: skip
    assert (
        not Permissions.all().without(AccessResource.USERS, AccessResource.AUDIT).has("users:view")
    )
    assert Permissions.all().without(AccessResource.USERS).has("audit:view")


def test_presets_the_roles_and_keeps_users_to_owners() -> None:
    assert Role.OWNER.preset().equals(Permissions.all())
    assert (
        Role.ADMIN.preset().to_list() == Permissions.all().without(AccessResource.USERS).to_list()
    )
    assert Role.OPERATOR.preset().to_list() == [
        "dashboard:view",
        "rules:view", "rules:create", "rules:update", "rules:delete",
        "logs:view", "logs:export",
        "edge:view", "edge:create", "edge:update", "edge:delete", "edge:sync", "edge:test",
        "edge_credentials:view", "settings:view", "components:view",
        "api_keys:view", "api_keys:create", "api_keys:delete",
        "approvals:view", "approvals:update",
    ]  # fmt: skip
    assert Role.VIEWER.preset().to_list() == [
        "dashboard:view", "rules:view", "logs:view", "edge:view", "edge_credentials:view",
        "settings:view", "components:view", "approvals:view",
    ]  # fmt: skip
    assert Role.OWNER.grant(Permissions.none()).equals(Permissions.all())
    assert Role.VIEWER.grant().equals(Role.VIEWER.preset())
    assert not Role.ADMIN.grant(Permissions.all()).has("users:create")
    assert Role.OPERATOR.grant(Permissions.of(["users:view", "logs:view"])).to_list() == [
        "logs:view"
    ]

    for role in Role:
        assert role.preset().has("users:view") is (role is Role.OWNER)


def test_equal_sets_compare_equal() -> None:
    assert Permissions.of(["logs:view", "dashboard:view"]) == Permissions.of(
        ["dashboard:view", "logs:view"]
    )
    assert Permissions.is_valid("system:view")
    assert not Permissions.is_valid("system:update")


def test_checks_what_its_constructor_is_given_as_of_does() -> None:
    assert Permissions(["users:create", "rules:view", "rules:view"]) == Permissions.of(
        ["rules:view", "users:create"]
    )
    assert Permissions() == Permissions.none()

    with pytest.raises(ValueError, match='"bogus" is not a permission'):
        Permissions(("bogus", "users:create"))
    with pytest.raises(ValueError, match='"int" is not a permission'):
        Permissions([7])


@pytest.mark.parametrize("build", [Permissions, Permissions.of])
def test_refuses_one_string_where_a_list_of_permissions_is_wanted(build: object) -> None:
    with pytest.raises(TypeError, match=r"^The permissions must be a list, not one string\.$"):
        build("rules:view")  # type: ignore[operator]
