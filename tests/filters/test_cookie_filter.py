import pytest

from shieldon.clock.frozen_clock import FrozenClock
from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.inspection.filters.cookie_filter import CookieFilter
from shieldon.inspection.visitor import Visitor
from shieldon.storage.in_memory_counter_store import InMemoryCounterStore


@pytest.fixture
def clock() -> FrozenClock:
    return FrozenClock(1_728_000_000)


@pytest.fixture
def cookie_filter(clock: FrozenClock) -> CookieFilter:
    return CookieFilter(InMemoryCounterStore(clock), clock, limit=2, window=60)


def test_passes_visitors_that_carry_the_cookie_without_counting_them(
    cookie_filter: CookieFilter,
) -> None:
    for _ in range(10):
        visitor = Visitor("192.0.2.1", headers={"Cookie": "a=b; ssjd=1; c=d"})
        assert cookie_filter.inspect(visitor) is None

    assert cookie_filter.inspect(Visitor("192.0.2.1")) is None


def test_challenges_a_client_that_keeps_coming_without_the_cookie(
    cookie_filter: CookieFilter,
) -> None:
    assert cookie_filter.inspect(Visitor("192.0.2.1")) is None
    assert cookie_filter.inspect(Visitor("192.0.2.1", headers={"Cookie": "ssjd=0"})) is None

    verdict = cookie_filter.inspect(Visitor("192.0.2.1", headers={"Cookie": "other=1"}))

    assert verdict is not None
    assert verdict.action is Action.CHALLENGE
    assert verdict.reason is Reason.MISSING_JS_COOKIE
    assert verdict.context == {"limit": 2, "period": 60, "retry_after": 60}


def test_forgives_after_the_window(cookie_filter: CookieFilter, clock: FrozenClock) -> None:
    for _ in range(3):
        cookie_filter.inspect(Visitor("192.0.2.1"))

    clock.advance(60)

    assert cookie_filter.inspect(Visitor("192.0.2.1")) is None


@pytest.mark.parametrize("header", ["", ";;;", "ssjd", "=1", "ssjd1"])
def test_ignores_malformed_cookie_headers_instead_of_failing(
    cookie_filter: CookieFilter, header: str
) -> None:
    assert cookie_filter.inspect(Visitor("192.0.2.1", headers={"Cookie": header})) is None


def test_renders_the_script_that_sets_the_cookie() -> None:
    cookie_filter = CookieFilter(InMemoryCounterStore(), FrozenClock(), name="js_ok", value="yes-1")

    assert cookie_filter.script() == (
        '<script>document.cookie="js_ok=yes-1; path=/; max-age=2592000; SameSite=Lax"'
        '+(location.protocol==="https:"?"; Secure":"");</script>'
    )
    assert cookie_filter.script('a"b').startswith('<script nonce="a&quot;b">')
    assert cookie_filter.script("").startswith("<script>")
    assert cookie_filter.script("<'&>").startswith('<script nonce="&lt;&#039;&amp;&gt;">')


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("", "1"), ("a b", "1"), ("ssjd", '";alert(1);"'), ("ssjd", ""), ("a=b", "1"),
        ("ssjd", "x" * 65), ("ssjd\n", "1"), ("ssjd", "1\n"),
    ],
)  # fmt: skip
def test_only_accepts_plain_tokens_as_the_cookie_name_and_value(name: str, value: str) -> None:
    with pytest.raises(ValueError, match="may only contain"):
        CookieFilter(InMemoryCounterStore(), FrozenClock(), name=name, value=value)


@pytest.mark.parametrize(("limit", "window"), [(0, 60), (5, 0)])
def test_rejects_a_limit_or_window_below_one(limit: int, window: int) -> None:
    with pytest.raises(ValueError, match="at least"):
        CookieFilter(InMemoryCounterStore(), FrozenClock(), limit=limit, window=window)


def test_starts_the_count_of_the_client_over_when_reset(cookie_filter: CookieFilter) -> None:
    for _ in range(3):
        cookie_filter.inspect(Visitor("192.0.2.1"))

    cookie_filter.reset(Visitor("192.0.2.1"))
    verdicts = [cookie_filter.inspect(Visitor("192.0.2.1")) for _ in range(3)]

    assert verdicts[:2] == [None, None]
    assert verdicts[2] is not None
    assert verdicts[2].action is Action.CHALLENGE
