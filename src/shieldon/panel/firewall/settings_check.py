"""What the panel checks of a settings change before it is stored, beyond the schema."""

import re
from collections.abc import Sequence
from typing import Final, final

from shieldon.edge.edge_log import EdgeLog
from shieldon.edge.invalid_edge_setting import InvalidEdgeSetting
from shieldon.panel.firewall.edge_setup import DRIVERS, EdgeSetup
from shieldon.pipeline.running_pipeline import RunningPipeline
from shieldon.pipeline.stage_factory import StageFactory
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.invalid_probe_pattern import InvalidProbePattern
from shieldon.probes.probe_pattern import ProbePattern
from shieldon.settings.invalid_setting import InvalidSetting
from shieldon.settings.settings import Settings
from shieldon.settings.unreadable_secret import UnreadableSecret

# The CAPTCHA drivers this port builds, as the PHP package names them.
CAPTCHA_DRIVERS: Final = ("image", "pow", "slider", "recaptcha", "recaptcha_v3", "turnstile")
# The probe settings a change is checked for.
_PROBES: Final = (
    "probes.disabled_groups",
    "probes.enabled_groups",
    "probes.patterns",
    "probes.exceptions",
)
_PROVIDER: Final = re.compile(r"edge\.providers\.([a-z]+)\.")
_CREDENTIALS: Final = "edge.providers.google.credentials"


@final
class SettingsCheck:
    """What would break the firewall on the next request, refused before it is stored.

    PHP: the check UpdateSettings is given in the service provider: the
    CAPTCHA driver named must be one the site gives (``build(captchas=...)``;
    the six this port builds by default); an edge provider
    switched on must still be buildable from its settings (EdgeSetup's
    assertUsable); the probes' patterns and groups must fit (ProbeSettings's
    assertUsable). Raises ValueError (an InvalidSetting naming the setting
    when one is at fault).
    """

    __slots__ = ("_captchas", "_edge", "_pipeline")

    def __init__(
        self,
        edge: EdgeSetup,
        pipeline: RunningPipeline,
        captchas: Sequence[str] = CAPTCHA_DRIVERS,
    ) -> None:
        """``captchas``: the CAPTCHA drivers the site gives (all six this port builds)."""
        self._edge = edge
        self._pipeline = pipeline
        self._captchas = tuple(captchas)

    def __call__(self, settings: Settings, changed: list[str]) -> None:
        if "captcha.driver" in changed:
            driver = str(settings.get("captcha.driver", "image"))

            if driver not in self._captchas:
                given = ", ".join(self._captchas)
                msg = (
                    f'The CAPTCHA driver "{driver}" cannot be used: it is not one of {given}.'
                    if given
                    else f'The CAPTCHA driver "{driver}" cannot be used: the site gives no '
                    "CAPTCHA (build(captchas=...))."
                )
                raise ValueError(msg)

        self._edges(settings, changed)
        self._probes(settings, changed)

    def _edges(self, settings: Settings, changed: Sequence[str]) -> None:
        if _CREDENTIALS in changed and settings.is_stored(_CREDENTIALS):
            key = self._edge.secret(settings, _CREDENTIALS)

            if key is not None and not key.lstrip().startswith("{"):
                msg = (
                    "The Google credentials must be the service account's JSON key; a path "
                    "to the key file can only be set in static_settings."
                )
                raise InvalidSetting(msg, _CREDENTIALS)

        affected: list[str] = []

        for key in changed:
            if key == "edge.drivers":
                affected = list(DRIVERS)
                break

            if found := _PROVIDER.match(key):
                affected.append(found[1])

        drivers = EdgeSetup.drivers(settings)

        if "edge.drivers" in changed:
            for name in drivers:
                if name not in DRIVERS:
                    msg = f'"{name}" is not an edge driver; use {", ".join(DRIVERS)}.'
                    raise InvalidSetting(msg, "edge.drivers")

        for name in (name for name in DRIVERS if name in affected and name in drivers):
            try:
                self._edge.provider(settings, name)
            except InvalidEdgeSetting as error:
                field = (
                    error.key[len(name) + 1 :]
                    if error.key is not None and error.key.startswith(f"{name}_")
                    else None
                )
                key = "edge.drivers" if field is None else f"edge.providers.{name}.{field}"
                raise InvalidSetting(EdgeLog.describe(error), key) from error
            except UnreadableSecret as error:
                raise InvalidSetting(str(error), error.key) from error

    def _probes(self, settings: Settings, changed: Sequence[str]) -> None:
        keys = [key for key in _PROBES if key in changed]

        if not keys:
            return

        for key in ("probes.patterns", "probes.exceptions"):
            for pattern in settings.strings(key) if key in keys else []:
                try:
                    ProbePattern.parse(pattern)
                except InvalidProbePattern as error:
                    msg = f'Setting "{key}": {error}'
                    raise InvalidSetting(msg, key) from error

        factory = StageFactory(self._pipeline.context(settings, self._pipeline.layout(settings)))
        groups = factory.probe_groups()

        for key, on in (("probes.disabled_groups", False), ("probes.enabled_groups", True)):
            switchable = [name for name in groups if (name in DefaultCatalogue.OFF) is on]
            unknown = [
                name for name in settings.strings(key) if key in keys and name not in switchable
            ]

            if unknown:
                why = (
                    "the catalogue has no such group off by default"
                    if on
                    else "the catalogue has no such group on by default"
                )
                msg = f'Setting "{key}" does not accept "{'", "'.join(unknown)}": {why}.'
                raise InvalidSetting(msg, key)

        try:
            factory.probe_catalogue()
        except InvalidProbePattern as error:
            key = "probes.exceptions" if error.in_exceptions else "probes.patterns"
            key = key if key in keys else keys[0]
            msg = f'Setting "{key}": {error}'
            raise InvalidSetting(msg, key) from error
