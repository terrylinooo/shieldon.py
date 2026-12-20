"""UpdateSettingsTest.php: an administrator changes settings at run time."""

from collections.abc import Sequence
from dataclasses import dataclass

import pytest
from tests.fakes.recording_dispatcher import RecordingDispatcher
from tests.fakes.reversing_secret_box import ReversingSecretBox

from shieldon.actions.update_settings import UpdateSettings
from shieldon.events.settings_updated import SettingsUpdated
from shieldon.settings.invalid_setting import InvalidSetting
from shieldon.settings.settings import Settings
from shieldon.settings.settings_schema import SettingsSchema
from shieldon.storage.in_memory_settings_repository import InMemorySettingsRepository


@dataclass
class Setup:
    store: InMemorySettingsRepository
    events: RecordingDispatcher
    update: UpdateSettings


@pytest.fixture
def s() -> Setup:
    store = InMemorySettingsRepository()
    events = RecordingDispatcher()
    update = UpdateSettings(
        store,
        SettingsSchema.defaults(),
        {"bans": {"escalation": {"within": 5, "reset_after": 1800}}},
        events,
    )

    return Setup(store, events, update)


def test_stores_typed_values_and_returns_the_settings_in_force(s: Setup) -> None:
    settings = s.update({"filters.frequency.per_minute": "30", "pages.show_reason": "true"})

    assert s.store.all() == {"filters.frequency.per_minute": 30, "pages.show_reason": True}
    assert settings.get("filters.frequency.per_minute") == 30
    assert settings.get("bans.escalation.reset_after") == 1800
    assert s.events.events == [
        SettingsUpdated(("filters.frequency.per_minute", "pages.show_reason"), ())
    ]


def test_forgets_keys_so_the_static_value_applies_again(s: Setup) -> None:
    s.update({"bans.escalation.within": 10, "filters.cookie.limit": 3})
    settings = s.update({}, ["bans.escalation.within"])

    assert s.store.all() == {"filters.cookie.limit": 3}
    assert settings.get("bans.escalation.within") == 5


@pytest.mark.parametrize(
    ("values", "forget", "key"),
    [
        pytest.param({"stages": ["Evil"]}, [], None, id="not editable"),
        pytest.param(
            {"filters.cookie.limit": 2, "filters.cookie.window": 0},
            [],
            "filters.cookie.window",
            id="out of range",
        ),
        pytest.param(
            {"bans.escalation.within": 3600},
            [],
            "bans.escalation.within",
            id="inconsistent with the static value",
        ),
        pytest.param({}, ["database.connection"], None, id="forget an unknown key"),
        pytest.param(
            {"filters.cookie.limit": 4},
            ["filters.cookie.limit"],
            "filters.cookie.limit",
            id="store and forget",
        ),
        pytest.param(
            {"logs.retention_days": 36_501},
            [],
            "logs.retention_days",
            id="a retention beyond a hundred years",
        ),
    ],
)
def test_writes_nothing_when_a_value_is_refused_naming_the_setting_at_fault(
    s: Setup, values: dict[str, object], forget: Sequence[str], key: str | None
) -> None:
    s.store.put({"filters.cookie.limit": 3})

    with pytest.raises(InvalidSetting) as raised:
        s.update(values, forget)

    assert raised.value.key == key
    assert s.store.all() == {"filters.cookie.limit": 3}
    assert s.events.events == []


def test_writes_nothing_and_announces_nothing_when_nothing_changes(s: Setup) -> None:
    s.store.put({"filters.cookie.limit": 3})

    assert s.update({}).get("filters.cookie.limit") == 3
    assert s.events.events == []


def test_lets_a_check_refuse_the_settings_before_they_are_written(s: Setup) -> None:
    seen: list[list[str]] = []

    def check(settings: Settings, changed: list[str]) -> None:
        seen.append(changed)

        if settings.get("captcha.driver") == "nope":
            msg = "no such driver"
            raise ValueError(msg)

    update = UpdateSettings(s.store, SettingsSchema.defaults(), {}, s.events, check)

    update({"captcha.driver": "turnstile", "filters.cookie.limit": 3})

    with pytest.raises(ValueError, match="no such driver"):
        update({"captcha.driver": "nope"})

    assert s.store.all() == {"captcha.driver": "turnstile", "filters.cookie.limit": 3}
    assert seen == [["captcha.driver", "filters.cookie.limit"], ["captcha.driver"]]
    assert len(s.events.events) == 1


def test_stores_a_credential_sealed_and_gives_it_back_sealed(s: Setup) -> None:
    box = ReversingSecretBox()
    update = UpdateSettings(s.store, SettingsSchema.defaults(), {}, s.events, None, box)

    settings = update(
        {"edge.providers.cloudflare.api_token": "token", "edge.providers.aws.session_token": ""}
    )
    token = settings.secret("edge.providers.cloudflare.api_token", box)

    assert s.store.all() == {
        "edge.providers.aws.session_token": None,
        "edge.providers.cloudflare.api_token": "sealed:nekot",
    }
    assert settings.get("edge.providers.cloudflare.api_token") == "sealed:nekot"
    assert token is not None
    assert token.reveal() == "token"


def test_refuses_to_store_a_credential_in_clear(s: Setup) -> None:
    with pytest.raises(
        InvalidSetting,
        match=(
            r'Setting "edge\.providers\.cloudflare\.api_token" is a secret and is stored only '
            r"encrypted, which needs a SecretBox\."
        ),
    ):
        s.update({"edge.providers.cloudflare.api_token": "token"})


def test_clears_a_credential_without_a_box(s: Setup) -> None:
    s.update({"edge.providers.cloudflare.api_token": None})

    assert s.store.all() == {"edge.providers.cloudflare.api_token": None}


def test_works_without_static_settings_or_a_dispatcher() -> None:
    store = InMemorySettingsRepository()
    update = UpdateSettings(store, SettingsSchema.defaults())

    assert (
        update({"filters.cookie.limit": 4}, ["pages.show_reason"]).get("filters.cookie.limit") == 4
    )
    assert store.all() == {"filters.cookie.limit": 4}
