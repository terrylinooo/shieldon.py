"""A crawler identified by its user agent and verified by its DNS domains."""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import final

from shieldon import _php
from shieldon.inspection.rules.fragments import Fragments
from shieldon.net.hostname import Hostname


@final
@dataclass(frozen=True, slots=True, init=False)
class TrustedBot:
    """A crawler identified by its user agent and verified by its DNS domains.

    - ``user_agents``: case-insensitive fragments of the bot's User-Agent.
    - ``domains``: domains its crawler hostnames belong to.
    """

    name: str
    user_agents: tuple[str, ...]
    domains: tuple[str, ...]

    def __init__(self, name: str, user_agents: Iterable[object], domains: Iterable[object]) -> None:
        """Raise ValueError when the name is blank or a list is empty."""
        if _php.trim(name) == "":
            msg = "A trusted bot needs a name."
            raise ValueError(msg)

        agents = Fragments.of(user_agents, f'trusted bot "{name}" user agent')
        owned = Fragments.of(domains, f'trusted bot "{name}" domain')

        if not agents or not owned:
            msg = f'Trusted bot "{name}" needs at least one user agent and one domain.'
            raise ValueError(msg)

        object.__setattr__(self, "name", name)
        object.__setattr__(self, "user_agents", agents)
        object.__setattr__(self, "domains", owned)

    def is_claimed_by(self, user_agent: str) -> bool:
        return Fragments.find(user_agent, self.user_agents) is not None

    def owns(self, hostname: str) -> bool:
        return any(Hostname.is_within(hostname, domain) for domain in self.domains)

    @classmethod
    def defaults(cls) -> list["TrustedBot"]:
        """The search engines and social networks 2.x trusted.

        With their documented crawler user agents and reverse DNS domains.
        Domains that anyone can get a PTR record under (googleusercontent.com,
        cloud hosting) are left out on purpose.
        """
        return [
            cls(
                "google",
                [
                    "Googlebot",
                    "AdsBot-Google",
                    "Mediapartners-Google",
                    "APIs-Google",
                    "Google-InspectionTool",
                    "GoogleOther",
                    "Storebot-Google",
                    "FeedFetcher-Google",
                ],
                ["googlebot.com", "google.com"],
            ),
            cls("bing", ["bingbot", "msnbot", "BingPreview", "adidxbot"], ["search.msn.com"]),
            cls("yahoo", ["Yahoo! Slurp"], ["crawl.yahoo.net", "yahoo.com", "yahoo.net"]),
            cls(
                "yandex",
                ["YandexBot", "yandex.com/bots"],
                ["yandex.com", "yandex.net", "yandex.ru"],
            ),
            cls(
                "facebook",
                ["facebookexternalhit", "facebookcatalog", "meta-externalagent"],
                ["fbsv.net"],
            ),
            cls("twitter", ["Twitterbot"], ["twttr.com"]),
        ]


def qualified_name() -> str:
    """The class's full name, as messages about the wrong type of crawler give it."""
    return f"{TrustedBot.__module__}.{TrustedBot.__qualname__}"


def as_crawlers(entries: Iterable[object], what: str) -> tuple[TrustedBot, ...]:
    """``entries`` as TrustedBots. Raise ValueError when one is not a TrustedBot."""
    listed: list[TrustedBot] = []

    for bot in entries:
        if not isinstance(bot, TrustedBot):
            msg = f"{what} must be {qualified_name()} instances."
            raise ValueError(msg)

        listed.append(bot)

    return tuple(listed)
