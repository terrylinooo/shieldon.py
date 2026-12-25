import random
import re
from collections import Counter
from datetime import UTC, datetime

import pytest

from shieldon.honeypot.trap import Trap
from shieldon.honeypot.trap_generator import TrapGenerator
from shieldon.honeypot.trap_set import TrapSet


def seeded_generator(seed: int = 7) -> TrapGenerator:
    # A seeded source for repeatable tests; the generator uses secrets by default.
    return TrapGenerator(random.Random(seed))  # noqa: S311


def test_makes_the_number_of_traps_asked_around_the_default_keywords() -> None:
    traps = TrapGenerator().generate(32, now=datetime(2026, 12, 13, 8, tzinfo=UTC))
    families = Counter(trap.family for trap in traps.traps)

    assert len(traps.traps) == 32
    assert traps.generated_at == datetime(2026, 12, 13, 8, tzinfo=UTC)
    # Spread evenly: every keyword twice.
    assert families == dict.fromkeys(TrapGenerator.KEYWORDS, 2)


def test_makes_paths_that_look_real_each_with_a_random_id_or_token_in_lower_case() -> None:
    traps = seeded_generator().generate(100)

    for trap in traps.traps:
        assert Trap.PATH.fullmatch(trap.path)
        assert trap.path == trap.path.lower()
        assert re.search(r"/(?:[0-9a-f]{6,10}|[0-9]{5,7})(?:/|\Z)", trap.path)
        assert Trap.NAME.fullmatch(trap.name)
        assert not re.search(r"[0-9]{3}|^(?:api|v[0-9]|internal|rest)", trap.name)

        # A wallet's name shows in its paths.
        if trap.family in {"apple-pay", "paypal", "google-pay"}:
            assert f"/{trap.family}/" in trap.path


def test_names_a_trap_after_what_it_does() -> None:
    names = {trap.name for trap in seeded_generator().generate(100, ["apple-pay"]).traps}

    assert names == {
        "paymentsApplePayValidateMerchant",
        "checkoutApplePaySession",
        "walletsApplePayMerchantSession",
    }


def test_makes_a_different_set_each_time() -> None:
    def paths(traps: TrapSet) -> list[str]:
        return [trap.path for trap in traps.traps]

    random, another = (paths(TrapGenerator().generate(16)) for _ in range(2))
    seeded, same_seed = (paths(seeded_generator(1).generate(16)) for _ in range(2))

    assert random != another
    assert seeded == same_seed


def test_builds_general_traps_around_a_keyword_it_has_no_templates_for() -> None:
    traps = seeded_generator().generate(20, ["crypto", "paypal", "crypto", "3ds"])

    assert {trap.family for trap in traps.traps} == {"crypto", "paypal", "3ds"}

    for trap in traps.traps:
        if trap.family == "crypto":
            assert "/crypto/" in trap.path
            assert trap.name.startswith("crypto")

        if trap.family == "3ds":
            assert trap.name.startswith("endpoint3ds")


def test_never_uses_a_path_the_app_answers() -> None:
    refused: list[str] = []

    def allowed(path: str) -> bool:
        # The app answers every PayPal checkout path.
        if path.startswith("/checkout/paypal/"):
            refused.append(path)
            return False
        return True

    traps = seeded_generator().generate(30, ["paypal", "order"], allowed)

    assert refused
    assert not [trap for trap in traps.traps if trap.path.startswith("/checkout/paypal/")]
    assert len(traps.traps) == 30


def test_gives_up_when_every_path_is_refused() -> None:
    with pytest.raises(RuntimeError, match="Gave up after 151 paths"):
        seeded_generator().generate(3, ["paypal"], lambda _path: False)


def test_gives_up_when_the_same_paths_keep_coming() -> None:
    class Constant:
        """Always the lowest choice: every path of a keyword is the same."""

        def randint(self, a: int, b: int, /) -> int:
            return a

        def shuffle(self, x: object, /) -> None:
            return None

    with pytest.raises(RuntimeError, match="Gave up after 101 paths"):
        TrapGenerator(Constant()).generate(2, ["paypal"])


@pytest.mark.parametrize(
    ("count", "keywords", "message"),
    [
        pytest.param(0, [], "between 1 and 100 traps, 0 asked", id="none"),
        pytest.param(101, [], "between 1 and 100 traps, 101 asked", id="too many"),
        pytest.param(3, ["PayPal"], '"PayPal" is not a keyword', id="upper case"),
        pytest.param(3, ["pay/pal"], '"pay/pal" is not a keyword', id="a path"),
        pytest.param(3, [""], '"" is not a keyword', id="blank"),
    ],
)
def test_refuses_a_count_or_a_keyword_out_of_bounds(
    count: int, keywords: list[str], message: str
) -> None:
    with pytest.raises(ValueError, match=re.escape(message)):
        TrapGenerator().generate(count, keywords)


@pytest.mark.parametrize("keywords", ["paypal", b"paypal"])
def test_refuses_a_single_string_in_place_of_a_list_of_keywords(keywords: object) -> None:
    # Iterated, "paypal" would quietly be the keywords "p", "a", "y" and "l".
    with pytest.raises(TypeError, match="not one string"):
        TrapGenerator().generate(3, keywords)  # type: ignore[arg-type]
