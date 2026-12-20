"""The RuleRepository contract (tests/Contracts/RuleRepositoryContract.php).

Run against every store.

A test class inherits it and provides two fixtures: ``rules`` (the
RuleRepository) and ``clock``, the FrozenClock the repository reads.
"""

from datetime import datetime

import pytest

from shieldon.clock.frozen_clock import FrozenClock
from shieldon.clock.timestamp import Timestamp
from shieldon.contracts.rule_repository import RuleRepository
from shieldon.edge.desired_blocklist import DesiredBlocklist
from shieldon.enums.reason import Reason
from shieldon.enums.rule_type import RuleType
from shieldon.rules.rule import Rule


def at(offset: int = 0) -> datetime:
    return Timestamp.at(1_700_000_000 + offset)


class RuleRepositoryContract:
    def test_finds_nothing_for_an_unknown_address(self, rules: RuleRepository) -> None:
        assert rules.find("192.0.2.1") is None
        assert rules.count() == 0
        assert rules.list() == []

    def test_stores_and_finds_a_rule_exactly_as_saved(self, rules: RuleRepository) -> None:
        rule = Rule(
            "2001:db8::1",
            RuleType.TEMPORARY_DENY,
            Reason.MINUTELY_LIMIT,
            at(-10),
            at(3600),
            3,
            at(-2),
        )
        rules.save(rule)

        assert rules.find("2001:db8::1") == rule
        assert rules.find("2001:db8::2") is None

    def test_stores_a_rule_that_never_expires(
        self, rules: RuleRepository, clock: FrozenClock
    ) -> None:
        rule = Rule.deny("192.0.2.1", Reason.MANUAL_BAN, at())
        rules.save(rule)
        clock.advance(10 * 365 * 86400)

        assert rules.find("192.0.2.1") == rule

    def test_replaces_the_rule_of_the_same_address(self, rules: RuleRepository) -> None:
        rules.save(Rule.temporary_deny("192.0.2.1", Reason.MINUTELY_LIMIT, at(), at(60)))
        allow = Rule.allow("192.0.2.1", at())
        rules.save(allow)

        assert rules.find("192.0.2.1") == allow
        assert rules.count() == 1

    def test_treats_a_rule_as_gone_from_the_second_it_expires(
        self, rules: RuleRepository, clock: FrozenClock
    ) -> None:
        rules.save(Rule.temporary_deny("192.0.2.1", Reason.MINUTELY_LIMIT, at(), at(60)))
        clock.advance(59)

        assert rules.find("192.0.2.1") is not None
        assert rules.count() == 1

        clock.advance(1)

        assert rules.find("192.0.2.1") is None
        assert rules.count() == 0
        assert rules.list() == []
        assert rules.record_attempt("192.0.2.1", 5, 1800) == 0

    def test_deletes_a_rule_active_or_expired_and_says_whether_there_was_one(
        self, rules: RuleRepository, clock: FrozenClock
    ) -> None:
        rules.save(Rule.deny("192.0.2.1", Reason.MANUAL_BAN, at()))
        rules.save(Rule.temporary_deny("192.0.2.2", Reason.MINUTELY_LIMIT, at(), at(1)))
        clock.advance(5)

        assert rules.delete("192.0.2.1")
        assert rules.delete("192.0.2.2")
        assert not rules.delete("192.0.2.1")
        assert rules.find("192.0.2.1") is None

    def test_deletes_a_rule_only_when_it_is_of_one_of_the_given_types(
        self,
        rules: RuleRepository,
    ) -> None:
        rules.save(Rule.deny("192.0.2.1", Reason.MANUAL_BAN, at()))
        rules.save(Rule.allow("192.0.2.2", at()))

        assert not rules.delete("192.0.2.1", RuleType.ALLOW)
        assert rules.find("192.0.2.1") is not None
        assert not rules.delete("192.0.2.2", RuleType.DENY, RuleType.TEMPORARY_DENY)
        assert rules.find("192.0.2.2") is not None
        assert rules.delete("192.0.2.1", RuleType.DENY, RuleType.TEMPORARY_DENY)
        assert rules.delete("192.0.2.2", RuleType.ALLOW)
        assert rules.count() == 0

    def test_counts_attempts_made_in_quick_succession(
        self, rules: RuleRepository, clock: FrozenClock
    ) -> None:
        rules.save(Rule.temporary_deny("192.0.2.1", Reason.MINUTELY_LIMIT, at(), at(3600)))

        # The first attempt is measured from the rule's creation.
        clock.advance(5)
        assert rules.record_attempt("192.0.2.1", 5, 1800) == 1

        clock.advance(5)
        assert rules.record_attempt("192.0.2.1", 5, 1800) == 2

        found = rules.find("192.0.2.1")
        assert found is not None
        assert found.attempts == 2
        assert found.last_attempt_at == at(10)

    def test_keeps_the_count_after_a_pause_and_resets_it_after_a_long_one(
        self, rules: RuleRepository, clock: FrozenClock
    ) -> None:
        rules.save(Rule.temporary_deny("192.0.2.1", Reason.MINUTELY_LIMIT, at(), at(86400)))
        rules.record_attempt("192.0.2.1", 5, 1800)
        rules.record_attempt("192.0.2.1", 5, 1800)

        clock.advance(6)
        assert rules.record_attempt("192.0.2.1", 5, 1800) == 2

        clock.advance(1800)
        assert rules.record_attempt("192.0.2.1", 5, 1800) == 2

        clock.advance(1801)
        assert rules.record_attempt("192.0.2.1", 5, 1800) == 0
        found = rules.find("192.0.2.1")
        assert found is not None
        assert found.last_attempt_at == at(3607)

    def test_records_no_attempt_without_a_rule(self, rules: RuleRepository) -> None:
        assert rules.record_attempt("192.0.2.1", 5, 1800) == 0
        assert rules.find("192.0.2.1") is None

    def test_escalates_an_active_temporary_ban_to_a_permanent_one(
        self, rules: RuleRepository, clock: FrozenClock
    ) -> None:
        ban = Rule(
            "192.0.2.1",
            RuleType.TEMPORARY_DENY,
            Reason.MINUTELY_LIMIT,
            at(-10),
            at(3600),
            9,
            at(-1),
        )
        rules.save(ban)

        assert rules.escalate("192.0.2.1")
        assert rules.find("192.0.2.1") == ban.escalated(at())
        assert not rules.escalate("192.0.2.1")

        clock.advance(10 * 365 * 86400)
        found = rules.find("192.0.2.1")
        assert found is not None
        assert found.type is RuleType.DENY

    def test_escalates_nothing_but_an_active_temporary_ban(
        self, rules: RuleRepository, clock: FrozenClock
    ) -> None:
        allow = Rule.allow("192.0.2.1", at(-10))
        deny = Rule.deny("192.0.2.2", Reason.MANUAL_BAN, at(-10), at(60))
        expired = Rule.temporary_deny("192.0.2.3", Reason.MINUTELY_LIMIT, at(-10), at())
        for rule in (allow, deny, expired):
            rules.save(rule)

        assert not rules.escalate("192.0.2.1")
        assert not rules.escalate("192.0.2.2")
        assert not rules.escalate("192.0.2.3")
        assert not rules.escalate("192.0.2.4")
        assert rules.find("192.0.2.1") == allow
        assert rules.find("192.0.2.2") == deny
        assert rules.find("192.0.2.4") is None

        clock.advance(-1)
        assert rules.find("192.0.2.3") == expired

    def test_lifts_an_active_temporary_ban_and_nothing_else(
        self, rules: RuleRepository, clock: FrozenClock
    ) -> None:
        rules.save(Rule.temporary_deny("192.0.2.1", Reason.MINUTELY_LIMIT, at(-10), at(3600)))
        allow = Rule.allow("192.0.2.2", at(-10))
        deny = Rule.deny("192.0.2.3", Reason.MANUAL_BAN, at(-10), at(60))
        expired = Rule.temporary_deny("192.0.2.4", Reason.MINUTELY_LIMIT, at(-10), at())
        for rule in (allow, deny, expired):
            rules.save(rule)

        assert rules.lift("192.0.2.1")
        assert rules.find("192.0.2.1") is None
        assert not rules.lift("192.0.2.1")
        assert not rules.lift("192.0.2.2")
        assert not rules.lift("192.0.2.3")
        assert not rules.lift("192.0.2.4")
        assert not rules.lift("192.0.2.5")
        assert rules.find("192.0.2.2") == allow
        assert rules.find("192.0.2.3") == deny

        clock.advance(-1)
        assert rules.find("192.0.2.4") == expired

    def test_lists_active_rules_newest_first_then_by_address(self, rules: RuleRepository) -> None:
        b = Rule.deny("192.0.2.2", Reason.MANUAL_BAN, at(-10))
        a = Rule.deny("192.0.2.1", Reason.MANUAL_BAN, at(-10))
        newest = Rule.allow("2001:db8::1", at(-5))
        temporary = Rule.temporary_deny("192.0.2.3", Reason.HOURLY_LIMIT, at(-20), at(60))
        for rule in (b, a, newest, temporary):
            rules.save(rule)
        rules.save(Rule.temporary_deny("192.0.2.4", Reason.HOURLY_LIMIT, at(-20), at(-1)))

        assert rules.list() == [newest, a, b, temporary]
        assert rules.list(limit=2, offset=1) == [a, b]
        assert rules.list(RuleType.DENY) == [a, b]
        assert rules.list(RuleType.TEMPORARY_DENY) == [temporary]
        assert rules.count() == 4
        assert rules.count(RuleType.ALLOW) == 1

    def test_gives_the_bans_the_edge_gets_manual_or_for_good_newest_first_paged_by_key(
        self,
        rules: RuleRepository,
    ) -> None:
        manual = Rule.deny("192.0.2.1", Reason.MANUAL_BAN, at(-10), at(60))
        manual_b = Rule.deny("192.0.2.2", Reason.MANUAL_BAN, at(-10))
        older = Rule.deny("192.0.2.3", Reason.MANUAL_BAN, at(-30))
        for_good = Rule.deny("198.51.100.1", Reason.HONEYPOT, at(-5))
        for rule in (manual, manual_b, older, for_good):
            rules.save(rule)
        rules.save(Rule.deny("198.51.100.2", Reason.HONEYPOT, at(-1), at(86400)))
        rules.save(Rule.deny("198.51.100.3", Reason.MANUAL_BAN, at(-50), at(-1)))
        rules.save(Rule.temporary_deny("198.51.100.4", Reason.HOURLY_LIMIT, at(-1), at(60)))
        rules.save(Rule.allow("198.51.100.5", at(-1)))

        assert rules.edge_bans(True, 10) == [manual, manual_b, older]
        assert rules.edge_bans(True, 1, manual) == [manual_b]
        assert rules.edge_bans(True, 10, manual_b) == [older]
        assert rules.edge_bans(True, 10, older) == []
        assert rules.edge_bans(False, 10) == [for_good]
        assert rules.count_edge_bans() == 4

        # A newer ban saved, or the page's last deleted, between pages changes nothing after it.
        rules.save(Rule.deny("192.0.2.9", Reason.MANUAL_BAN, at()))
        rules.delete("192.0.2.1")

        assert rules.edge_bans(True, 10, manual) == [manual_b, older]

    def test_gives_as_edge_bans_exactly_the_rules_desired_blocklist_pushes_says_go_to_the_edge(
        self, rules: RuleRepository
    ) -> None:
        for i, reason in enumerate(Reason):
            for j, expires_in in enumerate((None, 60, -1)):
                expiry = None if expires_in is None else at(expires_in)
                rules.save(Rule.deny(f"192.0.{j}.{i}", reason, at(-10 - i), expiry))
                rules.save(
                    Rule.temporary_deny(
                        f"198.51.{j}.{i}", reason, at(-10 - i), expiry if expiry else at(60)
                    )
                )

            rules.save(Rule.deny(f"203.0.113.{i}", reason, at(-i), None if i % 2 == 0 else at(600)))

        rules.save(Rule.allow("2001:db8::1", at(-1)))
        pushed = sorted(
            {rule.ip for rule in rules.list(limit=1000) if DesiredBlocklist.pushes(rule)}
        )
        edge = sorted(
            {rule.ip for rule in [*rules.edge_bans(True, 1000), *rules.edge_bans(False, 1000)]}
        )

        assert edge == pushed
        assert rules.count_edge_bans() == len(pushed)

    @pytest.mark.parametrize(("limit", "offset"), [(0, 0), (1001, 0), (10, -1)])
    def test_rejects_a_page_out_of_bounds(
        self, rules: RuleRepository, limit: int, offset: int
    ) -> None:
        with pytest.raises(ValueError, match=r"limit|offset"):
            rules.list(limit=limit, offset=offset)

    def test_rejects_an_edge_page_out_of_bounds(self, rules: RuleRepository) -> None:
        with pytest.raises(ValueError, match=r"^The limit must be between 1 and 1000, 0 given\.$"):
            rules.edge_bans(True, 0)

    def test_prunes_rules_expired_at_or_before_a_time(self, rules: RuleRepository) -> None:
        rules.save(Rule.temporary_deny("192.0.2.1", Reason.MINUTELY_LIMIT, at(-100), at(-1)))
        rules.save(Rule.temporary_deny("192.0.2.2", Reason.MINUTELY_LIMIT, at(-100), at()))
        active = Rule.temporary_deny("192.0.2.3", Reason.MINUTELY_LIMIT, at(-100), at(1))
        permanent = Rule.deny("192.0.2.4", Reason.MANUAL_BAN, at(-100))
        rules.save(active)
        rules.save(permanent)

        assert rules.prune(at()) == 2
        assert rules.prune(at()) == 0
        assert rules.list() == [active, permanent]
