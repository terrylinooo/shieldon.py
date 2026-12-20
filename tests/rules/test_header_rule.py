import pytest

from shieldon.enums.reason import Reason
from shieldon.inspection.rules.header_rule import HeaderRule
from shieldon.inspection.visitor import Visitor


def browser_headers(**extra: str) -> dict[str, str]:
    return {"Accept": "text/html", "Accept-Language": "en", "Accept-Encoding": "gzip", **extra}


def test_denies_a_header_containing_a_listed_fragment() -> None:
    rule = HeaderRule({"X-Scanner": ["sqlmap", "nikto"], "Via": "evil-proxy"})
    scanner = rule.inspect(Visitor("192.0.2.1", headers={"x-scanner": "Nikto/2.5"}))
    proxy = rule.inspect(Visitor("192.0.2.1", headers={"Via": "1.1 EVIL-PROXY"}))

    assert scanner is not None
    assert scanner.reason is Reason.HEADER_DENIED
    assert proxy is not None
    assert proxy.detail == "via"
    assert rule.inspect(Visitor("192.0.2.1", headers={"Via": "1.1 cdn"})) is None
    assert rule.inspect(Visitor("192.0.2.1")) is None


def test_denies_a_request_missing_a_required_header() -> None:
    rule = HeaderRule(require=["Accept", "Accept-Language", "Accept-Encoding"])

    assert rule.inspect(Visitor("192.0.2.1", headers=browser_headers())) is None

    verdict = rule.inspect(
        Visitor("192.0.2.1", headers={"Accept": "text/html", "Accept-Encoding": "gzip"})
    )

    assert verdict is not None
    assert verdict.reason is Reason.HEADER_DENIED
    assert verdict.detail == "missing accept-language"


def test_treats_a_blank_required_header_as_missing() -> None:
    rule = HeaderRule(require=["Accept-Language"])
    verdict = rule.inspect(Visitor("192.0.2.1", headers={"Accept-Language": "  "}))

    assert verdict is not None
    assert verdict.reason is Reason.HEADER_DENIED


def test_does_nothing_without_configuration() -> None:
    assert HeaderRule().inspect(Visitor("192.0.2.1")) is None


@pytest.mark.parametrize(
    ("deny", "require"),
    [
        pytest.param({" ": "x"}, [], id="blank deny name"),
        pytest.param({"Via": ""}, [], id="blank fragment"),
        pytest.param({}, [""], id="blank required name"),
        pytest.param({}, [42], id="non-string required name"),
    ],
)
def test_rejects_blank_header_names_and_fragments(
    deny: dict[object, str], require: list[object]
) -> None:
    with pytest.raises(ValueError, match="non-blank string"):
        HeaderRule(deny, require)
