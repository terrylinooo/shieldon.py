import pytest

from shieldon.enums.reason import Reason
from shieldon.inspection.rules.user_agent_rule import UserAgentRule
from shieldon.inspection.visitor import Visitor


def test_denies_user_agents_containing_a_listed_fragment_case_insensitively() -> None:
    verdict = UserAgentRule(["AhrefsBot", "semrush"]).inspect(
        Visitor("192.0.2.1", "Mozilla/5.0 (compatible; SemrushBot/7~bl)")
    )

    assert verdict is not None
    assert verdict.reason is Reason.USER_AGENT_DENIED
    assert verdict.detail == "semrush"


def test_passes_other_user_agents() -> None:
    rule = UserAgentRule(["AhrefsBot"])

    assert (
        rule.inspect(Visitor("192.0.2.1", "Mozilla/5.0 (X11; Linux x86_64) Firefox/133.0")) is None
    )


def test_treats_fragments_as_text_not_patterns() -> None:
    rule = UserAgentRule(["bot.*(", "a|b"])
    verdict = rule.inspect(Visitor("192.0.2.1", "xx bot.*( yy"))

    assert rule.inspect(Visitor("192.0.2.1", "abot-crawler")) is None
    assert verdict is not None
    assert verdict.detail == "bot.*("


def test_ignores_letter_case_of_ascii_letters_only_as_php_stripos_does() -> None:
    assert UserAgentRule(["Été"]).inspect(Visitor("192.0.2.1", "éTÉ")) is None
    assert UserAgentRule(["été"]).inspect(Visitor("192.0.2.1", "x éTé y")) is not None


@pytest.mark.parametrize("user_agent", ["", "  \t"])
def test_denies_an_empty_or_blank_user_agent_only_when_asked_to(user_agent: str) -> None:
    verdict = UserAgentRule(deny_empty=True).inspect(Visitor("192.0.2.1", user_agent))

    assert UserAgentRule().inspect(Visitor("192.0.2.1", user_agent)) is None
    assert verdict is not None
    assert verdict.reason is Reason.USER_AGENT_DENIED
    assert verdict.detail == "empty user agent"


def test_rejects_blank_fragments_which_would_match_everyone() -> None:
    with pytest.raises(
        ValueError, match=r"^Every user agent fragment must be a non-blank string\.$"
    ):
        UserAgentRule(["curl", " "])


def test_rejects_one_string_for_a_list() -> None:
    with pytest.raises(TypeError, match="must be a list of strings, not one string"):
        UserAgentRule("curl")
