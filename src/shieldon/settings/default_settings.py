"""The firewall's settings as the configuration gives them before anything is stored."""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

# PHP's config/shieldon.php, as the package ships it, for the keys the
# panel reads: the editable settings (SettingsSchema) and the switches of
# the firewall and its log. The Settings page shows them as each
# setting's "default", the value forgetting a stored one brings back. A
# site gives its own with ``PanelOptions.static_settings`` (or
# ``build(static_settings=...)``), layered over these.
DEFAULT_SETTINGS: Final[Mapping[str, object]] = MappingProxyType(
    {
        "enabled": True,
        "bans": {
            "escalation": {
                "attempts": 10,
                "enabled": False,
                "reset_after": 1800,
                "within": 5,
            },
            "temporary_seconds": 3600,
        },
        "captcha": {
            "driver": "image",
        },
        "edge": {
            "drivers": [],
            "dry_run": False,
            "max_entries": 1000,
            "never_block": [],
            "providers": {
                "aws": {
                    "access_key_id": None,
                    "ipv4_set_id": None,
                    "ipv4_set_name": None,
                    "ipv6_set_id": None,
                    "ipv6_set_name": None,
                    "region": None,
                    "scope": "REGIONAL",
                    "secret_access_key": None,
                    "session_token": None,
                },
                "azure": {
                    "client_id": None,
                    "client_secret": None,
                    "ipv6": False,
                    "match_variable": None,
                    "policy_name": None,
                    "policy_type": "front_door",
                    "resource_group": None,
                    "subscription_id": None,
                    "tenant_id": None,
                },
                "cloudflare": {
                    "account_id": None,
                    "api_token": None,
                    "list_id": None,
                },
                "google": {
                    "credentials": None,
                    "ipv4_group": None,
                    "ipv6_group": None,
                    "location": "global",
                    "project_id": None,
                },
            },
            "skip_trusted_bots": True,
            "sync_on_change": True,
        },
        "filters": {
            "cookie": {
                "limit": 5,
                "window": 3600,
            },
            "frequency": {
                "per_day": 5000,
                "per_hour": 1000,
                "per_minute": 60,
                "per_second": 5,
            },
            "multi_session": {
                "limit": 5,
                "window": 3600,
            },
            "referer": {
                "limit": 10,
                "window": 3600,
            },
            "session_limit": {
                "limit": 1000,
                "period": 300,
            },
        },
        "honeypot": {
            "ban_cross_site": False,
            "ban_seconds": 86400,
        },
        "logs": {
            "enabled": True,
            "retention_days": 30,
        },
        "notifications": {
            "events": ["ban_escalated", "approval_requested"],
        },
        "pages": {
            "contact_url": None,
            "show_reason": False,
        },
        "probes": {
            "ban_after": 3,
            "ban_cross_site": False,
            "ban_seconds": 86400,
            "ban_window": 600,
            "disabled_groups": [],
            "enabled_groups": [],
            "exceptions": [],
            "patterns": [],
        },
        "rules": {
            "header": {
                "require": [],
            },
            "ip": {
                "allow": [],
                "deny": [],
                "deny_all": False,
            },
            "rdns": {
                "deny": ["webcrawler.link"],
                "require_forward_match": False,
                "require_hostname": False,
            },
            "trusted_bots": {
                "deny_impostors": True,
            },
            "user_agent": {
                "deny": [
                    "Ahrefs",
                    "roger",
                    "moz.com",
                    "MJ12bot",
                    "findlinks",
                    "Semrush",
                    "domain",
                    "copyright",
                    "archive",
                ],
                "deny_empty": False,
            },
        },
    }
)
