"""A resolver answering from fixed maps, recording every lookup."""

from collections.abc import Mapping, Sequence
from typing import final


@final
class FakeResolver:
    """A ``HostnameResolver`` answering from fixed maps, recording every lookup."""

    def __init__(
        self,
        ptr: Mapping[str, str] | None = None,
        addresses: Mapping[str, Sequence[str]] | None = None,
    ) -> None:
        self.lookups: list[str] = []
        self._ptr = dict(ptr or {})
        self._addresses = {name: list(ips) for name, ips in (addresses or {}).items()}

    def hostname(self, ip: str) -> str | None:
        self.lookups.append(f"ptr {ip}")
        return self._ptr.get(ip)

    def addresses(self, hostname: str) -> list[str]:
        self.lookups.append(f"addr {hostname}")
        return list(self._addresses.get(hostname, []))
