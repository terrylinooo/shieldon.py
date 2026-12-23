"""Accounts: the rules every account keeps."""

import pytest
from tests.fakes.panels import FAST_HASHER

from shieldon.access.permissions import Permissions
from shieldon.clock.frozen_clock import FrozenClock
from shieldon.enums.role import Role
from shieldon.panel.accounts.account import Account
from shieldon.panel.accounts.account_error import AccountError
from shieldon.panel.accounts.accounts import Accounts
from shieldon.panel.accounts.in_memory_account_store import InMemoryAccountStore
from shieldon.panel.auth.password_hasher import PasswordHasher

PASSWORD = "a long enough password"  # noqa: S105 -- a sample


@pytest.fixture
def accounts() -> Accounts:
    return Accounts(InMemoryAccountStore(), FAST_HASHER, FrozenClock(1_000))


def test_creates_an_account_with_its_role_preset(accounts: Accounts) -> None:
    ada = accounts.create("  Ada  ", "  Ada Lovelace ", PASSWORD, Role.OWNER)

    assert (ada.id, ada.username, ada.name, ada.created_at) == (1, "ada", "Ada Lovelace", 1_000)
    assert ada.permissions.equals(Permissions.all())
    assert accounts.has_owner()
    assert accounts.find(1) == ada
    assert accounts.find_by_username(" ADA ") == ada
    assert accounts.all() == [ada]
    assert accounts.verify_password(ada, PASSWORD)
    assert not accounts.verify_password(ada, "another password")
    assert accounts.store.password(ada.id) != PASSWORD


def test_names_an_account_after_its_username_by_default(accounts: Accounts) -> None:
    assert accounts.create("vera", " ", PASSWORD, Role.VIEWER).name == "vera"
    assert not accounts.has_owner()


def test_keeps_the_users_permissions_to_owners(accounts: Accounts) -> None:
    alan = accounts.create("alan", "", PASSWORD, Role.ADMIN, Permissions.all())

    assert not alan.permissions.has("users:view")
    assert alan.permissions.has("rules:view")


@pytest.mark.parametrize("username", ["a", "-ada", "ada lovelace", "a" * 65, "", "ad!a"])
def test_refuses_a_username_that_is_not_plain(accounts: Accounts, username: str) -> None:
    with pytest.raises(AccountError, match=r"^A username has 2 to 64") as raised:
        accounts.create(username, "", PASSWORD, Role.VIEWER)

    assert raised.value.field == "username"


def test_refuses_a_taken_username(accounts: Accounts) -> None:
    accounts.create("ada", "", PASSWORD, Role.OWNER)

    with pytest.raises(AccountError, match=r"^This username is taken") as raised:
        accounts.create("ADA", "", PASSWORD, Role.VIEWER)

    assert raised.value.field == "username"


@pytest.mark.parametrize(
    ("password", "message"),
    [
        ("short", "^A password has at least 12 characters"),
        ("x" * 257, "^A password has at most 256 characters"),
    ],
)
def test_refuses_a_password_too_short_or_too_long(
    accounts: Accounts, password: str, message: str
) -> None:
    with pytest.raises(AccountError, match=message) as raised:
        accounts.create("ada", "", password, Role.OWNER)

    assert raised.value.field == "password"


def test_refuses_a_name_too_long(accounts: Accounts) -> None:
    with pytest.raises(AccountError, match=r"^A name has at most 100 characters") as raised:
        accounts.create("ada", "n" * 101, PASSWORD, Role.OWNER)

    assert raised.value.field == "name"


def test_says_when_the_store_loses_the_account() -> None:
    class Forgetful(InMemoryAccountStore):  # type: ignore[misc]
        def find(self, account_id: int) -> Account | None:
            return None

    accounts = Accounts(Forgetful(), FAST_HASHER, FrozenClock(0))

    with pytest.raises(AccountError, match=r"^The account could not be read back"):
        accounts.create("ada", "", PASSWORD, Role.OWNER)


def test_sets_a_new_password_and_a_new_fingerprint(accounts: Accounts) -> None:
    ada = accounts.create("ada", "", PASSWORD, Role.OWNER)
    before = accounts.fingerprint(ada)
    accounts.set_password(ada, "another long password")

    assert accounts.verify_password(ada, "another long password")
    assert not accounts.verify_password(ada, PASSWORD)
    assert accounts.fingerprint(ada) != before
    assert len(before) == 64

    with pytest.raises(AccountError, match=r"^A password has at least 12"):
        accounts.set_password(ada, "short")


def test_signs_in_with_the_right_password_only(accounts: Accounts) -> None:
    ada = accounts.create("ada", "", PASSWORD, Role.OWNER)

    assert accounts.attempt(" ADA ", PASSWORD) == ada
    assert accounts.attempt("ada", "a wrong password") is None
    assert accounts.attempt("nobody", PASSWORD) is None
    assert accounts.attempt("ada", PASSWORD + "x" * 256) is None


def test_checks_a_hash_for_an_unknown_username_when_there_are_no_accounts(
    accounts: Accounts,
) -> None:
    assert accounts.attempt("nobody", PASSWORD) is None


def test_rehashes_a_password_with_a_lower_count_at_sign_in() -> None:
    store = InMemoryAccountStore()
    Accounts(store, PasswordHasher(iterations=500), FrozenClock(0)).create(
        "ada", "", PASSWORD, Role.OWNER
    )
    accounts = Accounts(store, FAST_HASHER, FrozenClock(0))

    assert (store.password(1) or "").startswith("$pbkdf2-sha256$i=500$")
    assert isinstance(accounts.attempt("ada", PASSWORD), Account)
    assert (store.password(1) or "").startswith("$pbkdf2-sha256$i=1000$")
    assert isinstance(accounts.attempt("ada", PASSWORD), Account)


def test_keeps_a_password_with_a_higher_count_at_sign_in() -> None:
    store = InMemoryAccountStore()
    Accounts(store, PasswordHasher(iterations=2000), FrozenClock(0)).create(
        "ada", "", PASSWORD, Role.OWNER
    )
    stored = store.password(1)
    accounts = Accounts(store, FAST_HASHER, FrozenClock(0))

    assert (stored or "").startswith("$pbkdf2-sha256$i=2000$")
    assert isinstance(accounts.attempt("ada", PASSWORD), Account)
    assert store.password(1) == stored


def test_checks_one_decoy_hash_made_with_the_current_count_for_unknown_usernames() -> None:
    hasher = PasswordHasher(iterations=1000)
    checked: list[str] = []
    real_verify = hasher.verify

    class Spy:
        iterations = hasher.iterations
        hash = hasher.hash
        needs_rehash = hasher.needs_rehash

        def verify(self, password: str, hashed: str) -> bool:
            checked.append(hashed)
            return real_verify(password, hashed)

    accounts = Accounts(InMemoryAccountStore(), Spy(), FrozenClock(0))  # type: ignore[arg-type]

    assert accounts.attempt("nobody", PASSWORD) is None
    assert accounts.attempt("someone", PASSWORD) is None
    assert len(checked) == 2
    assert checked[0] == checked[1]
    assert checked[0].startswith("$pbkdf2-sha256$i=1000$")


def test_records_a_sign_in(accounts: Accounts) -> None:
    ada = accounts.create("ada", "", PASSWORD, Role.OWNER)
    accounts.record_login(ada, "192.0.2.1")

    assert accounts.find(ada.id) is not None
    assert accounts.find(ada.id).last_login_at == 1_000  # type: ignore[union-attr]
