"""An account's second factor: a sealed TOTP secret, single-use codes (PHP: TwoFactorTest)."""

from urllib.parse import parse_qs, urlsplit

import pytest
from tests.fakes.panels import NOW, SECRET_KEY, SEED, seed_accounts

from shieldon.auth.recovery_codes import RecoveryCodes
from shieldon.auth.totp import Totp
from shieldon.clock.frozen_clock import FrozenClock
from shieldon.enums.two_factor_method import TwoFactorMethod
from shieldon.panel.accounts.account import Account
from shieldon.panel.accounts.account_error import AccountError
from shieldon.panel.accounts.in_memory_account_store import InMemoryAccountStore
from shieldon.panel.accounts.two_factor_record import TwoFactorRecord
from shieldon.panel.auth.panel_secret_box import PanelSecretBox
from shieldon.panel.auth.two_factor import TwoFactor

ADA_SECRET = "JBSWY3DPEHPK3PXP"  # noqa: S105 -- not the seed's, never valid


def setup() -> tuple[TwoFactor, InMemoryAccountStore, FrozenClock]:
    store = InMemoryAccountStore()
    seed_accounts(store)
    clock = FrozenClock(NOW)

    return TwoFactor(store, PanelSecretBox(SECRET_KEY), clock, "Shieldon"), store, clock


def account(store: InMemoryAccountStore, username: str) -> Account:
    found = store.find_by_username(username)
    assert found is not None

    return found


def seed_factor(username: str) -> dict[str, object]:
    return dict(next(u for u in SEED["users"] if u["username"] == username)["two_factor"])


def secret_of(username: str) -> str:
    return str(seed_factor(username)["secret"])


def test_begins_with_a_new_secret_and_turns_on_with_its_code() -> None:
    two_factor, store, clock = setup()
    vera = account(store, "vera")

    begun = two_factor.begin(vera)
    uri = urlsplit(begun["uri"])

    assert uri.scheme == "otpauth"
    assert uri.path == "/Shieldon:vera"
    assert parse_qs(uri.query)["secret"] == [begun["secret"]]
    assert store.two_factor(vera.id).secret != begun["secret"]  # sealed
    assert not account(store, "vera").two_factor
    assert two_factor.confirm(vera, "000000") is None

    codes = two_factor.confirm(vera, Totp.code(begun["secret"], NOW))

    assert codes is not None
    assert len(codes) == 10
    assert account(store, "vera").two_factor
    assert two_factor.recovery_left(account(store, "vera")) == 10
    # The code that confirmed it is used up.
    assert two_factor.verify(account(store, "vera"), Totp.code(begun["secret"], NOW)) is None

    clock.advance(30)

    assert two_factor.verify(account(store, "vera"), Totp.code(begun["secret"], NOW + 30)) is (
        TwoFactorMethod.TOTP
    )


def test_refuses_to_begin_while_on_and_to_confirm_nothing_begun() -> None:
    two_factor, store, _ = setup()

    with pytest.raises(AccountError, match="already on") as raised:
        two_factor.begin(account(store, "ada"))

    assert raised.value.field == "two_factor"
    assert two_factor.confirm(account(store, "vera"), "123456") is None
    assert two_factor.confirm(account(store, "ada"), Totp.code(ADA_SECRET, NOW)) is None


def test_a_recovery_code_signs_in_once() -> None:
    two_factor, store, _ = setup()
    ada = account(store, "ada")
    codes = seed_factor("ada")["recovery_codes"]
    assert isinstance(codes, list)
    code = str(codes[0])

    assert two_factor.verify(ada, code.upper()) is TwoFactorMethod.RECOVERY_CODE
    assert two_factor.recovery_left(ada) == 9
    assert two_factor.verify(ada, code) is None


def test_two_requests_with_one_code_pass_once(monkeypatch: pytest.MonkeyPatch) -> None:
    two_factor, store, _ = setup()
    ada = account(store, "ada")
    code = Totp.code(secret_of("ada"), NOW)
    store.use_step(ada.id, Totp.step(NOW))

    assert two_factor.verify(ada, code) is None

    stored = store.two_factor(ada.id)
    first = RecoveryCodes.generate(1)[0]
    store.set_two_factor(
        ada.id,
        TwoFactorRecord(
            stored.secret, stored.confirmed_at, (RecoveryCodes.hash(first),), stored.last_step
        ),
        NOW,
    )
    swap = InMemoryAccountStore.swap_recovery

    def raced(
        self: InMemoryAccountStore, account_id: int, before: tuple[str, ...], after: tuple[str, ...]
    ) -> bool:
        swap(self, account_id, before, after)  # the other request's, first

        return swap(self, account_id, before, after)

    monkeypatch.setattr(InMemoryAccountStore, "swap_recovery", raced)

    assert two_factor.verify(ada, first) is None


def test_renews_the_recovery_codes_only_while_on() -> None:
    two_factor, store, _ = setup()
    ada = account(store, "ada")
    before = store.two_factor(ada.id)

    codes = two_factor.regenerate(ada)

    assert len(set(codes)) == 10
    assert store.two_factor(ada.id).recovery == tuple(RecoveryCodes.hash_all(codes))
    assert store.two_factor(ada.id).secret == before.secret

    with pytest.raises(AccountError, match="is off"):
        two_factor.regenerate(account(store, "vera"))


def test_turns_off_and_forgets_the_secret() -> None:
    two_factor, store, _ = setup()
    ada = account(store, "ada")

    two_factor.disable(ada)

    assert store.two_factor(ada.id) == TwoFactorRecord()
    assert two_factor.verify(account(store, "ada"), Totp.code(secret_of("ada"), NOW)) is None


def test_a_secret_sealed_with_another_key_is_no_second_factor() -> None:
    store = InMemoryAccountStore()
    seed_accounts(store, secret_key=SECRET_KEY + "-old")
    two_factor = TwoFactor(store, PanelSecretBox(SECRET_KEY), FrozenClock(NOW), "Shieldon")

    assert two_factor.verify(account(store, "ada"), Totp.code(secret_of("ada"), NOW)) is None


def test_a_sealed_secret_that_is_not_base32_is_no_second_factor() -> None:
    two_factor, store, _ = setup()
    ada = account(store, "ada")
    stored = store.two_factor(ada.id)
    sealed = PanelSecretBox(SECRET_KEY).seal("not base32!")
    store.set_two_factor(ada.id, TwoFactorRecord(sealed, stored.confirmed_at), NOW)

    assert two_factor.verify(ada, "123456") is None
