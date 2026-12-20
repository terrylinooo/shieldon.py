"""SettingsTest.php: the settings schema, each setting's types and the settings in force."""

import re

import pytest
from tests.fakes.reversing_secret_box import ReversingSecretBox

from shieldon.contracts.secret_box import SecretBox
from shieldon.enums.setting_type import SettingType
from shieldon.settings.invalid_setting import InvalidSetting
from shieldon.settings.setting import Setting
from shieldon.settings.settings import Settings
from shieldon.settings.settings_schema import SettingsSchema
from shieldon.settings.unreadable_secret import UnreadableSecret

SCHEMA = SettingsSchema.defaults()


@pytest.fixture
def static() -> dict[str, object]:
    return {
        "stages": ["App\\Stage"],
        "filters": {"frequency": {"per_second": "5", "per_minute": 60, "per_hour": None}},
        "rules": {"ip": {"allow": ["10.0.0.0/8"], "deny_all": "false"}},
        "pages": {"contact_url": ""},
    }


def test_layers_stored_settings_over_the_static_configuration(static: dict[str, object]) -> None:
    settings = Settings.resolve(
        static,
        {
            "filters.frequency.per_minute": 30,
            "bans.temporary_seconds": None,
            "pages.show_reason": True,
        },
        SCHEMA,
    )

    assert settings.get("filters.frequency") == {
        "per_second": 5,
        "per_minute": 30,
        "per_hour": None,
    }
    assert settings.get("bans") == {"temporary_seconds": None}
    assert settings.boolean("pages.show_reason", False) is True
    assert settings.get("stages") == ["App\\Stage"]
    assert settings.is_stored("filters.frequency.per_minute")
    assert not settings.is_stored("filters.frequency.per_second")


def test_types_static_values_of_editable_keys_so_environment_strings_work(
    static: dict[str, object],
) -> None:
    settings = Settings.resolve(static, {}, SCHEMA)

    assert settings.nullable_integer("filters.frequency.per_second") == 5
    assert settings.boolean("rules.ip.deny_all", True) is False
    assert settings.get("pages.contact_url", "missing") is None
    assert settings.strings("rules.ip.allow") == ["10.0.0.0/8"]
    assert settings.get("filters.cookie.limit", "default") == "default"
    assert "per_minute" in settings.section("filters.frequency")


def test_ignores_stored_keys_the_schema_does_not_know(static: dict[str, object]) -> None:
    settings = Settings.resolve(static, {"stages": ["Evil"], "old.key": 1}, SCHEMA)

    assert settings.get("stages") == ["App\\Stage"]
    assert settings.get("old") is None


@pytest.mark.parametrize(
    ("static", "stored"),
    [
        pytest.param({}, {"filters.frequency.per_minute": 0}, id="stored zero limit"),
        pytest.param({}, {"rules.ip.deny": "not a list"}, id="stored string list"),
        pytest.param({}, {"rules.ip.deny": ["192.0.2.0/33"]}, id="stored bad CIDR"),
        pytest.param({"rules": {"ip": {"deny_all": "maybe"}}}, {}, id="static bool"),
        pytest.param({"filters": {"cookie": {"limit": 1.5}}}, {}, id="static float"),
        pytest.param(
            {},
            {"bans.escalation.within": 60, "bans.escalation.reset_after": 30},
            id="escalation windows reversed",
        ),
        pytest.param({}, {"captcha.driver": "../evil"}, id="unknown driver name"),
        pytest.param({}, {"rules.user_agent.deny": [" "]}, id="blank fragment"),
    ],
)
def test_refuses_a_stored_or_static_value_that_does_not_fit(
    static: dict[str, object], stored: dict[str, object]
) -> None:
    with pytest.raises(ValueError):  # noqa: PT011 -- PHP checks the class alone
        Settings.resolve(static, stored, SCHEMA)


def test_reads_typed_values_and_refuses_the_wrong_type() -> None:
    settings = Settings.resolve({"custom": "text"}, {}, SCHEMA)

    assert settings.integer("filters.cookie.limit", 5) == 5

    with pytest.raises(ValueError, match=re.escape('Setting "custom" must be an integer.')):
        settings.integer("custom", 1)


def test_lets_apps_add_settings() -> None:
    schema = SCHEMA.with_settings(Setting("app.max_items", SettingType.INT, min=1, max=10))

    assert Settings.resolve({}, {"app.max_items": "7"}, schema).get("app.max_items") == 7
    assert schema.has("app.max_items")
    assert not SCHEMA.has("app.max_items")

    with pytest.raises(ValueError, match="between 1 and 10"):
        Settings.resolve({}, {"app.max_items": 11}, schema)


@pytest.mark.parametrize(
    ("kind", "given", "expected"),
    [
        (SettingType.BOOL, "on", True),
        (SettingType.BOOL, "0", False),
        (SettingType.INT, "-3", -3),
        (SettingType.NULLABLE_INT, None, None),
        (SettingType.STRING, "x", "x"),
        (SettingType.NULLABLE_STRING, "", None),
        (SettingType.STRINGS, ["a", "b"], ["a", "b"]),
        (
            SettingType.IP_RANGES,
            ["2001:db8::/32", "192.0.2.1"],
            ["2001:db8::/32", "192.0.2.1"],
        ),
    ],
)
def test_normalizes_each_type(kind: SettingType, given: object, expected: object) -> None:
    assert Setting("a.b", kind).normalize(given) == expected


@pytest.mark.parametrize(
    ("kind", "given", "message"),
    [
        pytest.param(
            SettingType.STRING,
            5,
            'Setting "a.b" must be a string of at most 2048 bytes.',
            id="string from an integer",
        ),
        pytest.param(
            SettingType.STRING,
            "x" * 2049,
            'Setting "a.b" must be a string of at most 2048 bytes.',
            id="string too long",
        ),
        pytest.param(
            SettingType.STRINGS,
            ["a", 5],
            'Setting "a.b" must be a string of at most 2048 bytes.',
            id="list with an integer",
        ),
    ],
)
def test_refuses_a_value_of_the_wrong_type(kind: SettingType, given: object, message: str) -> None:
    with pytest.raises(ValueError, match=re.escape(message)):
        Setting("a.b", kind).normalize(given)


@pytest.mark.parametrize(
    "value",
    [
        pytest.param("text", id="a string"),
        pytest.param({"a": "b"}, id="a map"),
        pytest.param(["a", 1], id="a list with a number"),
    ],
)
def test_refuses_a_list_of_strings_that_is_not_a_list(value: object) -> None:
    with pytest.raises(ValueError, match=re.escape('Setting "custom" must be a list of strings.')):
        Settings.resolve({"custom": value}, {}, SCHEMA).strings("custom")


def test_accepts_only_the_choices_of_a_setting_that_lists_them() -> None:
    one = Setting("a.b", SettingType.STRING, choices=("one", "two"))
    many = Setting("a.c", SettingType.STRINGS, choices=("one", "two"))

    assert one.normalize("two") == "two"
    assert many.normalize(["two", "one"]) == ["two", "one"]

    with pytest.raises(ValueError, match=re.escape('Setting "a.b" does not accept "three".')):
        one.normalize("three")

    with pytest.raises(ValueError, match=re.escape('Setting "a.c" does not accept "three".')):
        many.normalize(["one", "three"])


def test_offers_the_notification_events_as_choices() -> None:
    assert SCHEMA.setting("notifications.events").choices == (
        "ban_escalated",
        "temporary_ban",
        "manual_ban",
        "honeypot_ban",
        "probe_ban",
        "stage_ban",
    )


def test_refuses_a_key_that_is_not_editable() -> None:
    with pytest.raises(ValueError, match="not a setting that can be changed"):
        SCHEMA.setting("stages")


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        pytest.param(" Cloudflare, aws,,cloudflare ", ["cloudflare", "aws"], id="string"),
        pytest.param(["Google", "azure"], ["google", "azure"], id="list"),
        pytest.param(None, [], id="null"),
        pytest.param("", [], id="empty"),
    ],
)
def test_reads_names_from_a_list_or_a_string_separated_by_commas(
    given: object, expected: list[str]
) -> None:
    assert Setting("a.b", SettingType.NAMES).normalize(given) == expected


def test_refuses_names_that_are_not_strings_or_not_among_its_choices() -> None:
    setting = Setting("a.b", SettingType.NAMES, choices=("one", "two"))

    assert setting.normalize("Two,one") == ["two", "one"]

    with pytest.raises(
        InvalidSetting, match=re.escape('Setting "a.b" does not accept "three", "four".')
    ):
        setting.normalize("one,three,four")

    with pytest.raises(
        InvalidSetting,
        match=re.escape('Setting "a.b" must be a list of names, or names separated by commas.'),
    ):
        setting.normalize([1])

    with pytest.raises(InvalidSetting, match="must be a list of names"):
        setting.normalize({"a": "one"})


def test_takes_a_secret_as_a_string_or_null_and_never_quotes_it() -> None:
    setting = Setting("a.b", SettingType.SECRET)
    message = re.escape('Setting "a.b" must be a string of at most 65536 bytes, or null.')

    assert setting.normalize("token") == "token"
    assert setting.normalize("") is None
    assert setting.normalize(None) is None
    assert setting.normalize("x" * 65_536) == "x" * 65_536

    with pytest.raises(InvalidSetting, match=message):
        setting.normalize(["token"])

    with pytest.raises(InvalidSetting, match=message) as raised:
        setting.normalize("y" * 65_537)

    assert "yyyy" not in str(raised.value)


def test_lets_the_edge_firewalls_be_set_up_at_run_time() -> None:
    settings = Settings.resolve(
        {
            "edge": {
                "drivers": "cloudflare,gcp",
                "max_entries": "50",
                "providers": {"azure": {"ipv6": "false"}},
            }
        },
        {},
        SCHEMA,
    )

    assert settings.get("edge.drivers") == ["cloudflare", "gcp"]
    assert settings.get("edge.max_entries") == 50
    assert settings.get("edge.providers.azure.ipv6") is False
    assert SCHEMA.setting("edge.providers.cloudflare.api_token").type is SettingType.SECRET
    assert SCHEMA.setting("edge.providers.aws.scope").type is SettingType.NULLABLE_STRING

    with pytest.raises(InvalidSetting, match="between 1 and 1000000"):
        Settings.resolve({"edge": {"max_entries": 0}}, {}, SCHEMA)


def test_gives_a_credential_in_a_secret_the_static_one_as_it_is_a_stored_one_opened() -> None:
    box = ReversingSecretBox()
    settings = Settings.resolve(
        {
            "edge": {
                "providers": {
                    "cloudflare": {"api_token": "from-config"},
                    "aws": {"secret_access_key": "from-config"},
                }
            }
        },
        {
            "edge.providers.aws.secret_access_key": box.seal("from-store"),
            "edge.providers.azure.client_secret": None,
        },
        SCHEMA,
    )

    token = settings.secret("edge.providers.cloudflare.api_token", None)
    key = settings.secret("edge.providers.aws.secret_access_key", box)

    assert token is not None
    assert token.reveal() == "from-config"
    assert key is not None
    assert key.reveal() == "from-store"
    assert settings.secret("edge.providers.azure.client_secret", None) is None
    assert settings.secret("edge.providers.google.credentials", box) is None


@pytest.mark.parametrize(
    ("box", "message"),
    [
        pytest.param(
            ReversingSecretBox(),
            'Setting "edge.providers.aws.secret_access_key" was stored encrypted with another '
            "key (was the encryption key, APP_KEY in Laravel, changed?) or altered: enter it "
            "again.",
            id="sealed elsewhere",
        ),
        pytest.param(
            None,
            'Setting "edge.providers.aws.secret_access_key" is stored sealed and needs a '
            "SecretBox to be opened.",
            id="no box",
        ),
    ],
)
def test_refuses_a_stored_credential_it_cannot_open_naming_it(
    box: SecretBox | None, message: str
) -> None:
    settings = Settings.resolve({}, {"edge.providers.aws.secret_access_key": "not sealed"}, SCHEMA)

    with pytest.raises(UnreadableSecret) as raised:
        settings.secret("edge.providers.aws.secret_access_key", box)

    assert str(raised.value) == message
    assert raised.value.key == "edge.providers.aws.secret_access_key"


def test_refuses_a_credential_that_is_not_a_string() -> None:
    with pytest.raises(ValueError, match=re.escape('Setting "custom" must be a string or null.')):
        Settings.resolve({"custom": ["a"]}, {}, SCHEMA).secret("custom", None)


# Python-only cases: the branches the PHP cases above leave out.


def test_names_a_setting_by_the_prefix_and_marks_a_stored_value() -> None:
    with pytest.raises(
        InvalidSetting, match=re.escape("shieldon.filters.cookie.limit (stored) must be at least 1")
    ):
        Settings.resolve({}, {"filters.cookie.limit": 0}, SCHEMA, "shieldon.")

    settings = Settings.resolve({"custom": 1, "flag": "yes"}, {}, SCHEMA, "shieldon.")

    with pytest.raises(ValueError, match=re.escape("shieldon.custom must be an array.")):
        settings.section("custom")

    with pytest.raises(ValueError, match=re.escape("shieldon.flag must be true or false.")):
        settings.boolean("flag", False)

    with pytest.raises(ValueError, match=re.escape("shieldon.flag must be an integer or null.")):
        settings.nullable_integer("flag")


@pytest.mark.parametrize(
    ("setting", "given", "message"),
    [
        (Setting("a.b", SettingType.INT, max=3), 4, 'Setting "a.b" must be at most 3, 4 given.'),
        (Setting("a.b", SettingType.INT), "1.5", 'Setting "a.b" must be an integer.'),
        (Setting("a.b", SettingType.INT), True, 'Setting "a.b" must be an integer.'),
        (Setting("a.b", SettingType.NULLABLE_INT), "x", "must be an integer or null."),
        (Setting("a.b", SettingType.BOOL), 1, 'Setting "a.b" must be true or false.'),
        (Setting("a.b", SettingType.BOOL), "maybe", 'Setting "a.b" must be true or false.'),
        (Setting("a.b", SettingType.STRING, pattern=re.compile(r"\Ax")), "y", 'accept "y"'),
        (Setting("a.b", SettingType.IP_RANGES), ["nope"], 'Setting "a.b": '),
        (Setting("a.b", SettingType.NAMES), ["x" * 2049], "must be a list of names"),
        (Setting("a.b", SettingType.SECRET), 5, "must be a string of at most 65536 bytes"),
        (Setting("a.b", SettingType.STRING), "é" * 1025, "at most 2048 bytes"),
    ],
)
def test_refuses_each_kind_of_wrong_value(setting: Setting, given: object, message: str) -> None:
    with pytest.raises(InvalidSetting, match=re.escape(message)) as raised:
        setting.normalize(given)

    assert raised.value.key == "a.b"


def test_reads_booleans_as_php_filter_var_does() -> None:
    setting = Setting("a.b", SettingType.BOOL)

    assert [setting.normalize(word) for word in (" YES ", "Off", "", "no", True)] == [
        True,
        False,
        False,
        False,
        True,
    ]


def test_refuses_a_setting_key_that_is_not_valid() -> None:
    with pytest.raises(ValueError, match="A setting key must be"):
        Setting("1bad", SettingType.INT)


def test_gives_out_copies_so_the_settings_in_force_never_change(
    static: dict[str, object],
) -> None:
    settings = Settings.resolve(static, {}, SCHEMA)

    every = settings.all()
    filters = every["filters"]
    assert isinstance(filters, dict)
    filters["frequency"] = "changed"
    allowed = settings.strings("rules.ip.allow")
    allowed.append("192.0.2.1")
    static["stages"] = []

    assert settings.get("filters.frequency.per_minute") == 60
    assert settings.strings("rules.ip.allow") == ["10.0.0.0/8"]
    assert settings.get("stages") == ["App\\Stage"]


def test_puts_a_setting_under_a_value_that_is_not_a_section() -> None:
    settings = Settings.resolve({"filters": "none"}, {"filters.cookie.limit": 2}, SCHEMA)

    assert settings.get("filters") == {"cookie": {"limit": 2}}
    assert settings.get("filters.cookie.limit.deeper", "missing") == "missing"


def test_keeps_the_box_error_as_the_cause_when_naming_the_setting() -> None:
    cause = ValueError("bad tag")
    error = UnreadableSecret.sealed_elsewhere(None, cause).for_key("a.b")

    assert error.key == "a.b"
    assert error.__cause__ is cause
    assert str(error).startswith('Setting "a.b" was stored encrypted')
    assert str(UnreadableSecret.sealed_elsewhere()).startswith("A stored secret was")


def test_lists_the_settings_sorted_by_key_and_replaces_a_key_given_again() -> None:
    keys = list(SCHEMA.all())
    schema = SCHEMA.with_settings(Setting("filters.cookie.limit", SettingType.INT, min=5))

    assert keys == sorted(keys)
    assert "edge.providers.azure.ipv6" in keys
    assert schema.setting("filters.cookie.limit").min == 5
    assert len(schema.all()) == len(keys)


def test_refuses_choices_given_as_one_string() -> None:
    # tuple("abc") would allow "a", "b" and "c" without a word.
    with pytest.raises(TypeError, match="not a string"):
        Setting("app.mode", SettingType.STRING, choices="abc")  # type: ignore[arg-type]


def test_is_built_only_by_resolve() -> None:
    # PHP's constructor is private: nothing is checked on the way in.
    with pytest.raises(TypeError, match=r"Settings\.resolve\(\)"):
        Settings({}, frozenset(), "", _token=object())
