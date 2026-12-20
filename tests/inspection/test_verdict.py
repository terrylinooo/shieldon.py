"""Interim tests for Verdict (no PHP test file of its own: the PHP stage tests cover it)."""

import pytest

from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.inspection.ban_request import BanRequest
from shieldon.inspection.verdict import Verdict


def test_builds_each_kind_of_verdict() -> None:
    assert Verdict.undecided_allow() == Verdict(Action.ALLOW, undecided=True)
    assert Verdict.allow(Reason.IP_ALLOWED, "x") == Verdict(Action.ALLOW, Reason.IP_ALLOWED, "x")
    assert Verdict.challenge(Reason.MISSING_REFERER).action is Action.CHALLENGE
    assert Verdict.queue().reason is Reason.ONLINE_LIMIT_REACHED
    assert Verdict.queue(context={"position": 3}).context == {"position": 3}
    assert Verdict.deny(Reason.HONEYPOT, ban=BanRequest.for_good()).ban == BanRequest.for_good()


def test_says_whether_it_allows() -> None:
    assert Verdict.allow().is_allowed()
    assert Verdict.undecided_allow().is_allowed()
    assert not Verdict.deny(Reason.IP_DENIED).is_allowed()


@pytest.mark.parametrize("action", [Action.ALLOW, Action.CHALLENGE, Action.QUEUE])
def test_refuses_a_ban_on_a_verdict_other_than_a_deny(action: Action) -> None:
    with pytest.raises(
        ValueError, match=f"^Only a deny verdict asks for a ban, not {action.value}"
    ):
        Verdict(action, Reason.IP_DENIED, ban=BanRequest.for_seconds(60))


def test_merges_a_context_over_its_own_keeping_the_new_keys_first() -> None:
    verdict = Verdict.deny(Reason.MANUAL_BAN, "rule list", {"stored_rule": "deny"})
    merged = verdict.with_context({"retry_after": 60, "stored_rule": "temporary_deny"})

    assert merged.context == {"retry_after": 60, "stored_rule": "temporary_deny"}
    assert list(merged.context) == ["retry_after", "stored_rule"]
    assert merged.detail == "rule list"
    assert verdict.context == {"stored_rule": "deny"}


def test_shows_the_visitor_only_the_visible_context() -> None:
    verdict = Verdict.queue(context={"position": 2, "limit": 10, "retry_after": 5})

    assert verdict.visible_context() == {"position": 2, "retry_after": 5}


def test_keeps_its_context_from_being_changed() -> None:
    context = {"position": 1}
    verdict = Verdict.queue(context=context)
    context["position"] = 9

    assert verdict.context == {"position": 1}

    with pytest.raises(TypeError):
        verdict.context["position"] = 2  # type: ignore[index]

    with pytest.raises(TypeError):
        hash(verdict)
