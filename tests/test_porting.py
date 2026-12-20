"""PORTING.md gate: the checklist matches the PHP source and its dependency order.

Every stage ends with mypy --strict and 100% coverage green, so a PHP file can
only be ported in or after the stage of every file it uses. The dependency
graph is the snapshot tests/data/php_core_deps.json, written by
scripts/php_deps.py, so this runs in CI without the PHP repository.
"""

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

import pytest
from scripts import php_deps

ROOT = Path(__file__).resolve().parent.parent
PORTING = ROOT / "PORTING.md"
SNAPSHOT = ROOT / "tests" / "data" / "php_core_deps.json"
STATUSES = frozenset({"todo", "partial", "done", "n/a"})
# Checklist rows that are not in the graph: the arch test and the Pest bootstrap.
OUTSIDE_THE_GRAPH = frozenset({"tests/ArchTest.php", "tests/Pest.php"})
ROW = re.compile(r"^\| `(?P<php>[^`]+)` \| (?P<target>.+?) \| (?P<stage>\d) \| (?P<status>.+?) \|$")


@dataclass(frozen=True, slots=True)
class Row:
    php: str
    target: str | None
    stage: int
    status: str


def parse_checklist(text: str) -> dict[str, Row]:
    section = text[text.index("## Checklist") :]
    rows: dict[str, Row] = {}
    for line in section.splitlines():
        match = ROW.match(line)
        if match is None:
            continue
        php = match["php"]
        assert php not in rows, f"{php} is listed twice"
        target = re.search(r"`([^`]+)`", match["target"])
        rows[php] = Row(
            php=php,
            target=target.group(1) if target else None,
            stage=int(match["stage"]),
            status=match["status"].split(" ", 1)[0],
        )
    return rows


def stage_violations(rows: dict[str, Row], deps: dict[str, list[str]]) -> list[str]:
    return [
        f"{name} (stage {rows[name].stage}) uses {dep} (stage {rows[dep].stage})"
        for name, uses in sorted(deps.items())
        for dep in uses
        if rows[dep].stage > rows[name].stage
    ]


def status_violations(rows: dict[str, Row], deps: dict[str, list[str]], root: Path) -> list[str]:
    problems = [
        f"{row.php}: unknown status {row.status!r}"
        for row in rows.values()
        if row.status not in STATUSES
    ]
    for name, uses in sorted(deps.items()):
        if rows[name].status != "done":
            continue
        problems += [
            f"{name} is done but {dep} is not" for dep in uses if rows[dep].status != "done"
        ]
        target = rows[name].target
        if target is None or not (root / target).is_file():
            problems.append(f"{name} is done but its target {target} does not exist")
    return problems


def checklist() -> dict[str, Row]:
    return parse_checklist(PORTING.read_text(encoding="utf-8"))


def snapshot() -> dict[str, list[str]]:
    deps: dict[str, list[str]] = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    return deps


# -- the rules ---------------------------------------------------------------


def test_the_checklist_lists_every_php_file_once() -> None:
    listed = set(checklist()) - OUTSIDE_THE_GRAPH

    assert sorted(listed - set(snapshot())) == [], "listed but not in the PHP source"
    assert sorted(set(snapshot()) - listed) == [], "in the PHP source but not listed"


def test_rows_outside_the_graph_are_listed() -> None:
    assert set(checklist()) >= OUTSIDE_THE_GRAPH


def test_no_file_is_ported_before_what_it_uses() -> None:
    assert stage_violations(checklist(), snapshot()) == []


def test_statuses_are_known_and_done_means_done() -> None:
    assert status_violations(checklist(), snapshot(), ROOT) == []


def test_the_port_is_complete() -> None:
    # Stage 8 closed the port: every PHP file is ported, or has no Python
    # counterpart for a reason its row gives.
    unfinished = [row.php for row in checklist().values() if row.status not in {"done", "n/a"}]

    assert unfinished == []


def php_source() -> Path | None:
    configured = os.environ.get("SHIELDON_PHP_SOURCE")
    path = Path(configured) if configured else ROOT.parent / "shieldon"
    return path if (path / "src" / "Core").is_dir() else None


@pytest.mark.skipif(php_source() is None, reason="the PHP source is not next to this repository")
def test_the_snapshot_is_current() -> None:
    source = php_source()
    assert source is not None

    assert php_deps.graph(source) == snapshot(), (
        "regenerate: uv run python scripts/php_deps.py ../shieldon > tests/data/php_core_deps.json"
    )


# -- the checks themselves catch violations ----------------------------------

SAMPLE = """
## Checklist

| PHP file | Python target | Stage | Status |
| --- | --- | --- | --- |
| `src/Core/A.php` | `src/a.py` | 1 | done |
| `src/Core/B.php` | `src/b.py` (data) | 2 | todo |
| `src/Core/C.php` | none | 1 | maybe |
"""


def test_rows_are_parsed() -> None:
    rows = parse_checklist(SAMPLE)

    assert rows["src/Core/B.php"] == Row("src/Core/B.php", "src/b.py", 2, "todo")
    assert rows["src/Core/C.php"].target is None


def test_a_row_listed_twice_is_caught() -> None:
    with pytest.raises(AssertionError, match="listed twice"):
        parse_checklist(SAMPLE + "| `src/Core/A.php` | `src/a.py` | 1 | done |\n")


def test_a_dependency_on_a_later_stage_is_caught() -> None:
    deps = {"src/Core/A.php": ["src/Core/B.php"], "src/Core/B.php": [], "src/Core/C.php": []}

    assert stage_violations(parse_checklist(SAMPLE), deps) == [
        "src/Core/A.php (stage 1) uses src/Core/B.php (stage 2)"
    ]


def test_status_problems_are_caught(tmp_path: Path) -> None:
    deps = {"src/Core/A.php": ["src/Core/B.php"], "src/Core/B.php": [], "src/Core/C.php": []}

    assert status_violations(parse_checklist(SAMPLE), deps, tmp_path) == [
        "src/Core/C.php: unknown status 'maybe'",
        "src/Core/A.php is done but src/Core/B.php is not",
        "src/Core/A.php is done but its target src/a.py does not exist",
    ]


def test_the_graph_reads_php_dependencies(tmp_path: Path) -> None:
    core = tmp_path / "src" / "Core"
    (core / "Rules").mkdir(parents=True)
    (core / "Net").mkdir()
    (core / "Captcha" / "scripts").mkdir(parents=True)
    (tmp_path / "tests" / "Core").mkdir(parents=True)
    (tmp_path / "tests" / "Contracts").mkdir(parents=True)
    (core / "Net" / "Ip.php").write_text(
        "<?php\nnamespace Shieldon\\Core\\Net;\nfinal class Ip {}\n"
    )
    (core / "Rules" / "Rule.php").write_text(
        "<?php\nnamespace Shieldon\\Core\\Rules;\n"
        "use Shieldon\\Core\\Net\\Ip;\n"
        "/**\n * Prose naming Ban does not count.\n * @param  list<Ban>  $bans  Kept by Ban\n */\n"
        "final class Rule { public function __construct(public Ip $ip) {} }\n"
    )
    (core / "Rules" / "Ban.php").write_text(
        "<?php\nnamespace Shieldon\\Core\\Rules;\n// a Rule in a comment\nfinal class Ban {}\n"
    )
    (core / "Captcha" / "Slider.php").write_text(
        "<?php\nnamespace Shieldon\\Core\\Captcha;\n"
        "final class Slider {\n"
        "    const S = 'slider.js';\n"
        "    const B = \\Shieldon\\Core\\Rules\\Ban::class;\n"
        "}\n"
    )
    (core / "Captcha" / "scripts" / "slider.js").write_text("")
    (tmp_path / "tests" / "Contracts" / "RulesContract.php").write_text(
        "<?php\nfunction rulesContract(): void {}\n"
    )
    (tmp_path / "tests" / "Core" / "RuleTest.php").write_text(
        "<?php\nuse Shieldon\\Core\\Rules\\Rule;\nrulesContract();\n"
    )

    assert php_deps.graph(tmp_path) == {
        "src/Core/Captcha/Slider.php": [
            "src/Core/Captcha/scripts/slider.js",
            "src/Core/Rules/Ban.php",
        ],
        "src/Core/Captcha/scripts/slider.js": [],
        "src/Core/Net/Ip.php": [],
        "src/Core/Rules/Ban.php": [],
        "src/Core/Rules/Rule.php": ["src/Core/Net/Ip.php", "src/Core/Rules/Ban.php"],
        "tests/Contracts/RulesContract.php": [],
        "tests/Core/RuleTest.php": ["src/Core/Rules/Rule.php", "tests/Contracts/RulesContract.php"],
    }


def test_the_graph_script_needs_the_php_root(capsys: pytest.CaptureFixture[str]) -> None:
    assert php_deps.main(["php_deps.py"]) == 2
    assert "usage" in capsys.readouterr().err


def test_the_graph_script_writes_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    for folder in php_deps.ROOTS:
        (tmp_path / folder).mkdir(parents=True)
    (tmp_path / "src" / "Core" / "A.php").write_text("<?php\n")

    assert php_deps.main(["php_deps.py", str(tmp_path)]) == 0
    assert json.loads(capsys.readouterr().out) == {"src/Core/A.php": []}
