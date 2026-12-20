"""A site protected as the README shows it, on in-memory stores, for the middleware tests."""

from dataclasses import dataclass, field

from tests.fakes.fake_captcha import FakeCaptcha
from tests.fakes.recording_dispatcher import RecordingDispatcher

from shieldon.actions.ban_ip import BanIp
from shieldon.actions.resolve_challenge import ResolveChallenge
from shieldon.clock.frozen_clock import FrozenClock
from shieldon.firewall import Firewall
from shieldon.inspection.filters.frequency_filter import FrequencyFilter
from shieldon.inspection.inspection_pipeline import InspectionPipeline
from shieldon.inspection.rules.ip_rule import IpRule
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.middleware.guard import Guard
from shieldon.rules.escalation import Escalation
from shieldon.rules.temporary_bans import TemporaryBans
from shieldon.storage.in_memory_counter_store import InMemoryCounterStore
from shieldon.storage.in_memory_rule_repository import InMemoryRuleRepository


@dataclass
class ProtectedSite:
    """The firewall, its stores and a Guard with a CAPTCHA that passes the answer "human".

    Three requests a minute are allowed; the fourth trips the frequency
    filter and the address is challenged for an hour (a temporary ban).
    ``escalation`` makes a ban permanent after quick requests; ``events``
    keeps what the firewall dispatched.
    """

    clock: FrozenClock = field(default_factory=lambda: FrozenClock(1_700_000_000))
    captcha: FakeCaptcha = field(default_factory=FakeCaptcha)
    escalation: Escalation | None = None
    events: RecordingDispatcher = field(default_factory=RecordingDispatcher)

    def __post_init__(self) -> None:
        self.rules = InMemoryRuleRepository(self.clock)
        self.counters = InMemoryCounterStore(self.clock)
        self.pipeline = InspectionPipeline(
            [
                IpRule(allow=["127.0.0.1"]),
                RuleListRule(self.rules, self.clock, self.escalation),
                FrequencyFilter(self.counters, self.clock, per_minute=3),
            ]
        )
        self.firewall = Firewall(
            self.pipeline,
            self.events,
            temporary_bans=TemporaryBans(self.rules, self.clock, seconds=3600),
            clock=self.clock,
        )
        self.guard = Guard(
            self.firewall,
            captcha=self.captcha,
            resolve=ResolveChallenge(self.rules, self.pipeline),
        )
        self.ban = BanIp(self.rules, self.clock)
