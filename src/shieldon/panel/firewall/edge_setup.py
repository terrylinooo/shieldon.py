"""The edge firewalls as the settings in force set them up."""

from collections.abc import Callable, Mapping
from typing import Final, final

from shieldon.contracts.edge_blocklist import EdgeBlocklist
from shieldon.contracts.edge_http import EdgeHttp
from shieldon.contracts.secret_box import SecretBox
from shieldon.edge.aws_waf_ip_sets import AwsWafIpSets
from shieldon.edge.azure_waf_policy import AzureWafPolicy
from shieldon.edge.cloudflare_ip_list import CloudflareIpList
from shieldon.edge.edge_log import EdgeLog
from shieldon.edge.edge_providers import EdgeProviders
from shieldon.edge.edge_safety import EdgeSafety
from shieldon.edge.google_address_groups import GoogleAddressGroups
from shieldon.edge.invalid_edge_setting import InvalidEdgeSetting
from shieldon.enums.setting_type import SettingType
from shieldon.settings.invalid_setting import InvalidSetting
from shieldon.settings.settings import Settings
from shieldon.settings.settings_schema import SettingsSchema
from shieldon.settings.unreadable_secret import UnreadableSecret

# The built-in drivers, by name, with the service each talks to.
DRIVERS: Final[Mapping[str, str]] = {
    "cloudflare": CloudflareIpList.PROVIDER,
    "aws": AwsWafIpSets.PROVIDER,
    "google": GoogleAddressGroups.PROVIDER,
    "azure": AzureWafPolicy.PROVIDER,
}
_ALIASES: Final = {"gcp": "google"}


@final
class EdgeSetup:
    """The edge firewalls as the settings in force set them up (PHP: Edge\\EdgeSetup).

    Which drivers are on (``edge.drivers``), each provider built from its
    settings (``edge.providers.<name>.*``, the credentials opened with the
    settings' box), and the addresses the edge must never be told to
    block. Building a provider calls no network: only ``read()`` on it does.
    """

    __slots__ = ("_box", "_http")

    def __init__(self, http: EdgeHttp, box: SecretBox | None) -> None:
        """``box`` opens the credentials stored; None (no panel secret key) opens none."""
        self._http = http
        self._box = box

    @property
    def http(self) -> EdgeHttp:
        """The HTTP client the drivers send through, which also fetches the published ranges."""
        return self._http

    @staticmethod
    def drivers(settings: Settings) -> list[str]:
        """The drivers listed in ``edge.drivers``, lower case, each once (``gcp`` is ``google``)."""
        listed = settings.get("edge.drivers", [])
        names = listed.split(",") if isinstance(listed, str) else listed
        found: list[str] = []

        for name in names if isinstance(names, list) else []:
            clean = name.strip().lower() if isinstance(name, str) else ""
            clean = _ALIASES.get(clean, clean)

            if clean and clean not in found:
                found.append(clean)

        return found

    def providers(self, settings: Settings) -> tuple[dict[str, EdgeBlocklist], dict[str, str]]:
        """The drivers on that could be built, by name, and why each other could not."""
        failed: dict[str, str] = {}
        values: dict[str, object] = {}
        drivers = self.drivers(settings)

        for name in drivers:
            if name not in DRIVERS:
                failed[name] = _unknown(name)
                continue

            try:
                values |= self._values(settings, name)
            except (UnreadableSecret, InvalidSetting, ValueError) as error:
                failed[name] = describe(error)

        def report(error: Exception, name: str) -> None:
            failed[name] = describe(error)

        built = EdgeProviders.from_settings(self._http, values, report)

        for name in drivers:
            if name in DRIVERS and name not in built and name not in failed:
                failed[name] = _empty(name)

        return built, failed

    def provider(self, settings: Settings, name: str) -> EdgeBlocklist:
        """The provider ``name`` built from its settings, switched on in ``edge.drivers`` or not.

        Raises InvalidEdgeSetting for a name that is not a driver, one
        without credentials, or one its settings cannot build; the
        settings' own errors (UnreadableSecret, InvalidSetting) as they are.
        """
        name = _ALIASES.get(name, name)

        if name not in DRIVERS:
            raise InvalidEdgeSetting(_unknown(name))

        failures: list[Exception] = []

        def report(error: Exception, _name: str) -> None:
            failures.append(error)

        built = EdgeProviders.from_settings(self._http, self._values(settings, name), report)

        if failures:
            raise failures[0]

        if name not in built:
            raise InvalidEdgeSetting(_empty(name))

        return built[name]

    @staticmethod
    def safety(
        settings: Settings, is_trusted_bot: Callable[[str], bool] | None = None
    ) -> EdgeSafety:
        """The addresses never pushed: the reserved ranges, ``edge.never_block`` and the allow list.

        And the crawlers ``is_trusted_bot`` verifies, which the sync gives
        when ``edge.skip_trusted_bots`` is on and the trusted crawlers'
        stage runs; the panel's pages do not look them up.
        InvalidEdgeSetting when an entry is malformed.
        """
        return EdgeSafety(
            settings.strings("edge.never_block"), settings.strings("rules.ip.allow"), is_trusted_bot
        )

    def _values(self, settings: Settings, name: str) -> dict[str, object]:
        """The settings of ``name`` as ``EdgeProviders.from_settings()`` reads them."""
        values = {
            f"{name}_{field}": value
            for field, value in settings.section(f"edge.providers.{name}").items()
        }

        for field, kind in SettingsSchema.EDGE_PROVIDERS[name].items():
            if kind is SettingType.SECRET:
                values[f"{name}_{field}"] = self.secret(settings, f"edge.providers.{name}.{field}")

        return values

    def secret(self, settings: Settings, key: str) -> str | None:
        """A credential in force, opened when stored; UnreadableSecret when it cannot be."""
        secret = settings.secret(key, self._box if settings.is_stored(key) else None)

        return None if secret is None else secret.reveal()


def describe(error: BaseException) -> str:
    """What a failure to set up an edge says, safe to show: it never quotes a credential."""
    if isinstance(error, UnreadableSecret | InvalidSetting):
        return str(error)

    message = EdgeLog.describe(error)

    if isinstance(error, InvalidEdgeSetting) and error.key is not None:
        for name in DRIVERS:
            if error.key.startswith(f"{name}_"):
                return f"{message} (edge.providers.{name}.{error.key[len(name) + 1 :]})"

        return f"{message} ({'rules.ip.allow' if error.key == 'allowed' else f'edge.{error.key}'})"

    return message


def _unknown(name: str) -> str:
    return f'"{name}" is not an edge driver; use {", ".join(DRIVERS)}.'


def _empty(name: str) -> str:
    return (
        f"The {DRIVERS[name]} edge has no credentials: set them on the panel's Edge firewalls"
        f" page or in the configuration (edge.providers.{name})."
    )
