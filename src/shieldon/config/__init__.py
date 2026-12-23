"""Where everything is stored, chosen by configuration: the stores, the firewall, the panel.

``ShieldonConfig`` says where (from a mapping, JSON, a file or the
environment); ``build()`` makes every store it chooses and returns them in
a ``Setup`` for the application to mount. Making each store in code
stays the other way, for anything the configuration does not cover.
"""

from shieldon.config.config_error import ConfigError
from shieldon.config.setup import Setup, build
from shieldon.config.shieldon_config import (
    CountersConfig,
    DatabaseConfig,
    PanelConfig,
    SessionsConfig,
    ShieldonConfig,
)

__all__ = [
    "ConfigError",
    "CountersConfig",
    "DatabaseConfig",
    "PanelConfig",
    "SessionsConfig",
    "Setup",
    "ShieldonConfig",
    "build",
]
