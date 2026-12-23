"""The frontend's own words: the keys the contract lists, worded for this port."""

import re
from pathlib import Path

import pytest

from shieldon.inspection.described_stage import DescribedStage
from shieldon.pipeline.builtin_stages import BuiltinStages

ROOT = Path(__file__).resolve().parents[2]
PORT = ROOT / "resources" / "panel" / "src" / "i18n" / "port"
README = ROOT / "contracts" / "panel" / "README.md"
LOCALES = sorted(path.stem for path in PORT.glob("*.ts"))

# What names the PHP package, its framework or its commands. (".env" is
# checked in the messages only: the scanner probes look for that path.)
PHP_WORDS = re.compile(
    r"config/shieldon\.php|artisan|shieldon:|x-shieldon::|Laravel|laravel/|"
    r"TrustProxies|PHP-FPM|\bBlade\b|\bPHP\b|SHIELDON_TRUSTED_PROXY_PRESET"
)
ENV_FILE = re.compile(r"\.env\b")

# Listed keys that keep upstream's words (PANEL.md): TrustedBotRule is this
# port's class too, the edge ranges are in the database every server reads
# (SqlEdgeRanges) as PHP's are, and the three rows are ones this port never
# sends.
KEPT = (
    "help.edge.skip_trusted_bots",
    "ranges.intro",
    "system.row.environment",
    "system.row.config_cached",
    "system.row.routes_cached",
)
MESSAGE = re.compile(r"^  '([^']+)': '((?:[^'\\]|\\.)*)',$", re.M)

# The Rule components page: the default order is the stages given in code.
ORDER_KEYS = (
    "components.how.config",
    "components.stored",
    "components.fromConfig",
    "components.resetConfirm",
    "components.resetDone",
)


def listed_keys() -> list[str]:
    section = README.read_text().split("### The frontend's own words", 1)[1]
    table = section.split("| Key | Page | What it names |", 1)[1].split("\n\n", 1)[0]

    return re.findall(r"^\| `([^`]+)` \|", table, re.M)


def messages(locale: str) -> dict[str, str]:
    return dict(MESSAGE.findall((PORT / f"{locale}.ts").read_text()))


def test_reads_the_contracts_list_and_every_locale() -> None:
    assert len(LOCALES) == 15
    assert "components.how.config" in listed_keys()
    assert "system.row.mcp_package" in listed_keys()


@pytest.mark.parametrize("locale", LOCALES)
def test_words_every_listed_key_in_every_locale_without_the_php_package(locale: str) -> None:
    words = messages(locale)

    for key in listed_keys():
        if key in KEPT:
            assert key not in words, key
            continue

        assert key in words, key
        assert not PHP_WORDS.search(words[key]), (key, words[key])
        assert not ENV_FILE.search(words[key]), (key, words[key])


@pytest.mark.parametrize("locale", LOCALES)
def test_says_the_default_order_comes_from_the_stages_given_to_build(locale: str) -> None:
    words = messages(locale)

    for key in ORDER_KEYS:
        assert "build(stages=...)" in words[key], (key, words[key])

    # static_settings gives switches only (pipeline.order is read from the store).
    assert "pipeline.enabled" in words["components.how.config"]
    assert "pipeline.disabled" in words["components.how.config"]


@pytest.mark.parametrize("stage_class", BuiltinStages.CLASSES, ids=lambda c: c.__name__)
def test_describes_every_built_in_stage_without_the_php_package(
    stage_class: type[DescribedStage],
) -> None:
    description = stage_class.describe().description

    assert not PHP_WORDS.search(description), description
