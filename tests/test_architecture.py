"""Architecture gate, the counterpart of tests/ArchTest.php in the PHP project.

Every module under src/shieldon is parsed with ``ast`` (never imported), so a
rule holds even for code that no test runs. PORTING.md lists which PHP rules
are ported and the stage that adds each of the others.
"""

import ast
import re
import sys
import tomllib
from collections.abc import Iterator
from pathlib import Path

import pytest
from coverage.config import DEFAULT_EXCLUDE

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src" / "shieldon"
PACKAGE = "shieldon"
MIDDLEWARE = f"{PACKAGE}.middleware"
PANEL = f"{PACKAGE}.panel"
# The admin panel sits on the core; only the command line and the configuration
# (shieldon.config, which builds it) use it.
PANEL_USERS = ("panel", "cli", "config")
CONFIG = f"{PACKAGE}.config"
# The configuration imports the panel, so whatever imports it imports the
# panel too: only the command line (and the configuration itself) may.
CONFIG_USERS = ("config", "cli")

# Web frameworks and servers the core must never touch. All of them are
# third-party, so the stdlib rule already rejects them; the list keeps the
# reason explicit and catches a vendored copy with the same name.
WEB_FRAMEWORKS = frozenset(
    {
        "aiohttp",
        "bottle",
        "django",
        "falcon",
        "fastapi",
        "flask",
        "litestar",
        "pyramid",
        "quart",
        "sanic",
        "starlette",
        "tornado",
        "uvicorn",
        "werkzeug",
    }
)

DEBUG_CALLS = frozenset({"print", "breakpoint", "pprint"})
DEBUG_MODULES = frozenset({"pdb", "ipdb", "pprint"})
ENUM_BASES = frozenset({"Enum", "IntEnum", "StrEnum", "Flag", "IntFlag"})
# Randomness comes from `secrets` only (CSPRNG).
INSECURE_RANDOM = frozenset({"random"})
DYNAMIC_IMPORTS = frozenset({"import_module", "__import__"})
# Network I/O goes through a contract (HttpClient, EdgeHttp, WebhookPoster),
# never straight to these. urllib.parse is pure and stays allowed.
NETWORK_MODULES = frozenset(
    {
        "asyncio",
        "ftplib",
        "http",
        "imaplib",
        "poplib",
        "selectors",
        "smtplib",
        "socket",
        "socketserver",
        "ssl",
        "telnetlib",
        "urllib",
        "xmlrpc",
    }
)
PURE_NETWORK_HELPERS = frozenset({"urllib.parse"})
QUERY_IMPORTS = frozenset({PACKAGE, "datetime", "dataclasses", "typing"})
RULE_SQL = "shieldon.storage.sql.rule_sql"
# coverage.py's own exclusion of a "pragma: no cover" comment (with or
# without the colon), read case-insensitively so no spelling slips past.
PRAGMA = re.compile(next(regex for regex in DEFAULT_EXCLUDE if "pragma" in regex), re.IGNORECASE)
JUSTIFIED_PRAGMA = re.compile(r"# pragma: no cover -- platform: \S")


def sources() -> Iterator[tuple[str, str]]:
    for path in sorted(SRC.rglob("*.py")):
        yield path.relative_to(SRC.parent).as_posix(), path.read_text(encoding="utf-8")


def modules() -> Iterator[tuple[str, ast.Module]]:
    for name, source in sources():
        yield name, ast.parse(source)


def imported_modules(tree: ast.Module) -> Iterator[str]:
    """Every module a file imports, by full dotted name (relative ones as the package)."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                yield PACKAGE
            elif node.module is not None:
                yield node.module
                for alias in node.names:
                    yield f"{node.module}.{alias.name}"


def imported_roots(tree: ast.Module) -> Iterator[str]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name.split(".")[0]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                yield PACKAGE
            elif node.module is not None:
                yield node.module.split(".")[0]


def foreign_imports(tree: ast.Module) -> list[str]:
    allowed = sys.stdlib_module_names | {PACKAGE, "__future__"}
    return sorted({root for root in imported_roots(tree) if root not in allowed})


def framework_imports(tree: ast.Module) -> list[str]:
    return sorted({root for root in imported_roots(tree) if root in WEB_FRAMEWORKS})


def debug_leftovers(tree: ast.Module) -> list[str]:
    found = {
        node.func.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in DEBUG_CALLS
    }
    found |= {root for root in imported_roots(tree) if root in DEBUG_MODULES}
    return sorted(found)


def enum_classes(tree: ast.Module) -> list[str]:
    names = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            for base in node.bases:
                name = base.attr if isinstance(base, ast.Attribute) else getattr(base, "id", "")
                if name in ENUM_BASES:
                    names.append(node.name)
    return names


def non_enum_classes(tree: ast.Module) -> list[str]:
    defined = {node.name for node in ast.walk(tree) if isinstance(node, ast.ClassDef)}
    return sorted(defined - set(enum_classes(tree)))


def in_enums_package(name: str) -> bool:
    return name.startswith(f"{PACKAGE}/enums/")


def in_middleware_package(name: str) -> bool:
    return name.startswith(f"{PACKAGE}/middleware/")


def insecure_random_imports(tree: ast.Module) -> list[str]:
    return sorted({root for root in imported_roots(tree) if root in INSECURE_RANDOM})


def middleware_imports(tree: ast.Module) -> list[str]:
    return sorted(
        {
            module
            for module in imported_modules(tree)
            if module == MIDDLEWARE or module.startswith(f"{MIDDLEWARE}.")
        }
    )


def panel_imports(tree: ast.Module) -> list[str]:
    return sorted(
        {
            module
            for module in imported_modules(tree)
            if module == PANEL or module.startswith(f"{PANEL}.")
        }
    )


def config_imports(tree: ast.Module) -> list[str]:
    return sorted(
        {
            module
            for module in imported_modules(tree)
            if module == CONFIG or module.startswith(f"{CONFIG}.")
        }
    )


def dynamic_imports(tree: ast.Module) -> list[str]:
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
            if name in DYNAMIC_IMPORTS:
                found.add(name)
    return sorted(found)


def in_package(name: str, *packages: str) -> bool:
    return any(name.startswith(f"{PACKAGE}/{package}/") for package in packages)


def top_level_classes(tree: ast.Module) -> list[ast.ClassDef]:
    return [node for node in tree.body if isinstance(node, ast.ClassDef)]


def decorator_names(cls: ast.ClassDef) -> set[str]:
    names = set()
    for decorator in cls.decorator_list:
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        names.add(target.attr if isinstance(target, ast.Attribute) else getattr(target, "id", ""))
    return names


def is_final(cls: ast.ClassDef) -> bool:
    return "final" in decorator_names(cls)


def is_frozen_dataclass(cls: ast.ClassDef) -> bool:
    for decorator in cls.decorator_list:
        if not isinstance(decorator, ast.Call):
            continue
        func = decorator.func
        name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
        frozen = any(
            keyword.arg == "frozen"
            and isinstance(keyword.value, ast.Constant)
            and keyword.value.value is True
            for keyword in decorator.keywords
        )
        if name == "dataclass" and frozen:
            return True
    return False


def is_protocol(cls: ast.ClassDef) -> bool:
    return any(
        (base.attr if isinstance(base, ast.Attribute) else getattr(base, "id", "")) == "Protocol"
        for base in cls.bases
    )


def non_final_classes(tree: ast.Module) -> list[str]:
    return [cls.name for cls in top_level_classes(tree) if not is_final(cls)]


def mutable_classes(tree: ast.Module) -> list[str]:
    return [
        cls.name
        for cls in top_level_classes(tree)
        if not (is_final(cls) and is_frozen_dataclass(cls))
    ]


def non_protocol_classes(tree: ast.Module) -> list[str]:
    return [cls.name for cls in top_level_classes(tree) if not is_protocol(cls)]


# Filters and rules that are helpers of the stages, not stages (as the PHP arch test ignores them).
NOT_STAGES = frozenset(
    {
        f"{PACKAGE}/inspection/filters/window.py",
        f"{PACKAGE}/inspection/rules/trusted_bot.py",
        f"{PACKAGE}/inspection/rules/fragments.py",
    }
)
STAGE_PROTOCOLS = frozenset({"Stage", "DescribedStage"})
# What an action may import besides shieldon: pure stdlib, no I/O.
PURE_STDLIB = frozenset(
    {"typing", "datetime", "dataclasses", "collections", "enum", "types", "abc", "functools"}
)


def base_names(cls: ast.ClassDef) -> set[str]:
    return {
        base.attr if isinstance(base, ast.Attribute) else getattr(base, "id", "")
        for base in cls.bases
    }


def non_stage_classes(tree: ast.Module) -> list[str]:
    return [cls.name for cls in top_level_classes(tree) if not base_names(cls) & STAGE_PROTOCOLS]


def non_invokable_classes(tree: ast.Module) -> list[str]:
    return [
        cls.name
        for cls in top_level_classes(tree)
        if not (
            is_final(cls)
            and any(
                isinstance(node, ast.FunctionDef) and node.name == "__call__" for node in cls.body
            )
        )
    ]


def impure_imports(tree: ast.Module) -> list[str]:
    return sorted({root for root in imported_roots(tree) if root not in PURE_STDLIB | {PACKAGE}})


def non_query_imports(tree: ast.Module) -> list[str]:
    return sorted({root for root in imported_roots(tree) if root not in QUERY_IMPORTS})


def rule_sql_imports(tree: ast.Module) -> list[str]:
    """Imports of the shared rule SQL, by any spelling an absolute import has."""
    return sorted(
        {
            name
            for name in imported_names(tree)
            if name == RULE_SQL
            or name.startswith(RULE_SQL + ".")
            or name == "shieldon.storage.sql.RuleSql"
        }
    )


def imported_names(tree: ast.Module) -> Iterator[str]:
    """What a file imports, by full dotted name: ``from a import b`` is ``a.b``."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name
        elif isinstance(node, ast.ImportFrom) and not node.level and node.module is not None:
            for alias in node.names:
                yield f"{node.module}.{alias.name}"


def network_imports(tree: ast.Module) -> list[str]:
    return sorted(
        {
            name
            for name in imported_names(tree)
            if name.split(".")[0] in NETWORK_MODULES
            and not any(
                name == helper or name.startswith(f"{helper}.") for helper in PURE_NETWORK_HELPERS
            )
        }
    )


def unjustified_pragmas(source: str) -> list[int]:
    return [
        number
        for number, line in enumerate(source.splitlines(), start=1)
        if PRAGMA.search(line) and not JUSTIFIED_PRAGMA.search(line)
    ]


def packages_without_init(root: Path) -> list[str]:
    folders = {root}
    for path in root.rglob("*.py"):
        folders |= {folder for folder in path.parents if folder.is_relative_to(root)}
    return sorted(
        folder.relative_to(root.parent).as_posix()
        for folder in folders
        if not (folder / "__init__.py").is_file()
    )


# -- the rules ---------------------------------------------------------------


def test_the_package_has_modules() -> None:
    assert any(True for _ in modules())


@pytest.mark.parametrize(("name", "tree"), list(modules()))
def test_only_stdlib_imports(name: str, tree: ast.Module) -> None:
    assert foreign_imports(tree) == [], f"{name} imports a non-stdlib module"


@pytest.mark.parametrize(("name", "tree"), list(modules()))
def test_core_stays_framework_agnostic(name: str, tree: ast.Module) -> None:
    assert framework_imports(tree) == [], f"{name} imports a web framework"


@pytest.mark.parametrize(("name", "tree"), list(modules()))
def test_no_debugging_leftovers(name: str, tree: ast.Module) -> None:
    assert debug_leftovers(tree) == [], f"{name} has debugging leftovers"


@pytest.mark.parametrize(("name", "tree"), list(modules()))
def test_enums_live_only_in_the_enums_package(name: str, tree: ast.Module) -> None:
    if not in_enums_package(name):
        assert enum_classes(tree) == [], f"{name} defines an enum outside shieldon/enums"


@pytest.mark.parametrize(("name", "tree"), list(modules()))
def test_the_enums_package_holds_only_enums(name: str, tree: ast.Module) -> None:
    if in_enums_package(name):
        assert non_enum_classes(tree) == [], f"{name} defines a non-enum class"


@pytest.mark.parametrize(("name", "tree"), list(modules()))
def test_only_secrets_provides_randomness(name: str, tree: ast.Module) -> None:
    assert insecure_random_imports(tree) == [], f"{name} imports random; use secrets"


@pytest.mark.parametrize(("name", "tree"), list(modules()))
def test_only_the_middleware_uses_the_middleware(name: str, tree: ast.Module) -> None:
    # The configuration assembles the middleware's Guard from the settings
    # in force (Setup.guard()), as Laravel's service provider does.
    if not in_middleware_package(name) and not in_package(name, "config"):
        assert middleware_imports(tree) == [], f"{name} imports {MIDDLEWARE}"


@pytest.mark.parametrize(("name", "tree"), list(modules()))
def test_only_the_panel_and_the_command_line_use_the_panel(name: str, tree: ast.Module) -> None:
    if not in_package(name, *PANEL_USERS):
        assert panel_imports(tree) == [], f"{name} imports {PANEL}: the core never needs it"


@pytest.mark.parametrize(("name", "tree"), list(modules()))
def test_only_the_command_line_uses_the_configuration(name: str, tree: ast.Module) -> None:
    if not in_package(name, *CONFIG_USERS):
        assert config_imports(tree) == [], (
            f"{name} imports {CONFIG}, and with it the panel: the core never needs it"
        )


@pytest.mark.parametrize(("name", "tree"), list(modules()))
def test_no_dynamic_imports(name: str, tree: ast.Module) -> None:
    assert dynamic_imports(tree) == [], f"{name} imports dynamically, which the rules cannot see"


@pytest.mark.parametrize(("name", "tree"), list(modules()))
def test_contracts_are_interfaces(name: str, tree: ast.Module) -> None:
    if in_package(name, "contracts"):
        assert non_protocol_classes(tree) == [], f"{name} defines a class that is not a Protocol"


@pytest.mark.parametrize(("name", "tree"), list(modules()))
def test_events_are_final_readonly_value_objects(name: str, tree: ast.Module) -> None:
    if in_package(name, "events"):
        assert mutable_classes(tree) == [], f"{name}: events are @final frozen dataclasses"


@pytest.mark.parametrize(("name", "tree"), list(modules()))
def test_alert_and_edge_classes_are_final(name: str, tree: ast.Module) -> None:
    if in_package(name, "alerts", "dispatch", "edge"):
        assert non_final_classes(tree) == [], f"{name} defines a class that is not @final"


@pytest.mark.parametrize(("name", "tree"), list(modules()))
def test_rules_and_filters_are_final_stages(name: str, tree: ast.Module) -> None:
    if in_package(name, "inspection/rules", "inspection/filters"):
        assert non_final_classes(tree) == [], f"{name} defines a class that is not @final"


@pytest.mark.parametrize(("name", "tree"), list(modules()))
def test_rules_and_filters_are_stages(name: str, tree: ast.Module) -> None:
    if in_package(name, "inspection/rules", "inspection/filters") and name not in NOT_STAGES:
        assert non_stage_classes(tree) == [], f"{name} defines a class that is not a Stage"


@pytest.mark.parametrize(("name", "tree"), list(modules()))
def test_storage_implementations_are_final(name: str, tree: ast.Module) -> None:
    if in_package(name, "storage"):
        assert non_final_classes(tree) == [], f"{name} defines a class that is not @final"


@pytest.mark.parametrize(("name", "tree"), list(modules()))
def test_the_shared_rule_sql_stays_inside_the_storage_layers(name: str, tree: ast.Module) -> None:
    if not in_package(name, "storage/sql"):
        assert rule_sql_imports(tree) == [], f"{name} uses the rule SQL outside storage/sql"


@pytest.mark.parametrize(("name", "tree"), list(modules()))
def test_panel_queries_are_final_readonly_and_depend_only_on_core(
    name: str, tree: ast.Module
) -> None:
    if in_package(name, "queries"):
        assert mutable_classes(tree) == [], f"{name}: queries are @final frozen dataclasses"
        assert non_query_imports(tree) == [], (
            f"{name} imports more than shieldon, datetime, dataclasses and typing"
        )


@pytest.mark.parametrize(("name", "tree"), list(modules()))
def test_actions_are_final_invokable_classes(name: str, tree: ast.Module) -> None:
    if in_package(name, "actions"):
        assert non_invokable_classes(tree) == [], f"{name}: actions are @final with __call__"


@pytest.mark.parametrize(("name", "tree"), list(modules()))
def test_actions_depend_only_on_core_and_pure_stdlib(name: str, tree: ast.Module) -> None:
    if in_package(name, "actions"):
        assert impure_imports(tree) == [], f"{name} imports more than shieldon and pure stdlib"


@pytest.mark.parametrize(("name", "tree"), list(modules()))
def test_alerts_captcha_and_edge_reach_the_network_only_through_contracts(
    name: str, tree: ast.Module
) -> None:
    if in_package(name, "alerts", "captcha", "dispatch", "edge"):
        assert network_imports(tree) == [], f"{name} does network I/O outside the contracts"


@pytest.mark.parametrize(("name", "source"), list(sources()), ids=[n for n, _ in sources()])
def test_coverage_pragmas_are_justified_platform_branches(name: str, source: str) -> None:
    assert unjustified_pragmas(source) == [], (
        f"{name}: write `# pragma: no cover -- platform: <reason>` or cover the line"
    )


def test_coverage_has_no_exclusion_patterns() -> None:
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    report = config["tool"]["coverage"]["report"]

    assert report["fail_under"] == 100
    assert report["include_namespace_packages"] is True
    assert not {"exclude_lines", "exclude_also", "partial_branches"} & set(report)
    assert "omit" not in config["tool"]["coverage"]["run"]


def test_every_package_has_an_init_module() -> None:
    assert packages_without_init(SRC) == [], "a package without __init__.py escapes coverage"


# -- the checks themselves catch violations ----------------------------------


def parse(source: str) -> ast.Module:
    return ast.parse(source)


def test_foreign_imports_are_caught() -> None:
    tree = parse("import json\nimport requests\nfrom yaml import safe_load\nfrom . import x\n")

    assert foreign_imports(tree) == ["requests", "yaml"]


def test_framework_imports_are_caught() -> None:
    tree = parse("from django.http import HttpRequest\nimport starlette.requests\n")

    assert framework_imports(tree) == ["django", "starlette"]


def test_debug_leftovers_are_caught() -> None:
    tree = parse("import pdb\nprint('x')\nbreakpoint()\nlogger.info('fine')\n")

    assert debug_leftovers(tree) == ["breakpoint", "pdb", "print"]


def test_enum_classes_are_found() -> None:
    tree = parse(
        "import enum\nfrom enum import StrEnum\n"
        "class A(StrEnum): ...\nclass B(enum.IntEnum): ...\nclass C: ...\n"
    )

    assert enum_classes(tree) == ["A", "B"]
    assert non_enum_classes(tree) == ["C"]


def test_enums_package_is_recognised() -> None:
    assert in_enums_package("shieldon/enums/reason.py")
    assert not in_enums_package("shieldon/net/ip_address.py")


def test_insecure_random_is_caught() -> None:
    tree = parse("import random\nfrom random import choice\nimport secrets\n")

    assert insecure_random_imports(tree) == ["random"]


def test_middleware_imports_are_caught() -> None:
    tree = parse(
        "import shieldon.middleware.asgi\nfrom shieldon import middleware\n"
        "from shieldon.middlewares import x\nfrom shieldon.net import ip_address\n"
    )

    assert middleware_imports(tree) == ["shieldon.middleware", "shieldon.middleware.asgi"]


def test_panel_imports_are_caught() -> None:
    tree = parse(
        "import shieldon.panel.asgi\nfrom shieldon import panel\n"
        "from shieldon.panels import x\nfrom shieldon.net import ip_address\n"
    )

    assert panel_imports(tree) == ["shieldon.panel", "shieldon.panel.asgi"]


def test_configuration_imports_are_caught() -> None:
    tree = parse(
        "import shieldon.config.setup\nfrom shieldon import config\n"
        "from shieldon.configs import x\nfrom shieldon.net import ip_address\n"
    )

    assert config_imports(tree) == ["shieldon.config", "shieldon.config.setup"]


def test_middleware_package_is_recognised() -> None:
    assert in_middleware_package("shieldon/middleware/asgi.py")
    assert not in_middleware_package("shieldon/firewall.py")


def test_dynamic_imports_are_caught() -> None:
    tree = parse("import importlib\nimportlib.import_module('x')\n__import__('y')\nlen([])\n")

    assert dynamic_imports(tree) == ["__import__", "import_module"]


def test_unjustified_pragmas_are_caught() -> None:
    source = (
        "a = 1  # pragma: no cover\n"
        "b = 2  # pragma: no cover -- platform: Windows has no fork()\n"
        "c = 3  # Pragma:  No  Cover\n"
        "d = 4  # pragma: no cover -- platform:\n"
        "e = 5  # pragma no cover\n"
        "f = 6  #pragma:nocover\n"
        "g = 7  # PRAGMA NO COVER -- platform: Windows has no fork()\n"
    )

    assert unjustified_pragmas(source) == [1, 3, 4, 5, 6, 7]


def test_packages_without_init_are_caught(tmp_path: Path) -> None:
    root = tmp_path / "shieldon"
    (root / "net").mkdir(parents=True)
    (root / "sub" / "deep").mkdir(parents=True)
    (root / "__init__.py").write_text("")
    (root / "net" / "__init__.py").write_text("")
    (root / "net" / "ip.py").write_text("")
    (root / "sub" / "deep" / "m.py").write_text("")

    assert packages_without_init(root) == ["shieldon/sub", "shieldon/sub/deep"]


def test_module_names_use_forward_slashes() -> None:
    assert all("\\" not in name for name, _ in sources())


def test_final_frozen_and_protocol_classes_are_recognised() -> None:
    tree = parse(
        "from dataclasses import dataclass\nimport typing\nfrom typing import Protocol, final\n"
        "@final\n@dataclass(frozen=True, slots=True)\nclass Event: ...\n"
        "@typing.final\n@dataclass\nclass Mutable: ...\n"
        "@dataclass(frozen=False)\nclass Thawed: ...\n"
        "@final\nclass Plain: ...\n"
        "class Contract(Protocol): ...\n"
        "class Other(typing.Protocol): ...\n"
        "def helper():\n    class Inner: ...\n"
    )

    assert non_final_classes(tree) == ["Thawed", "Contract", "Other"]
    assert mutable_classes(tree) == ["Mutable", "Thawed", "Plain", "Contract", "Other"]
    assert non_protocol_classes(tree) == ["Event", "Mutable", "Thawed", "Plain"]


def test_network_imports_are_caught() -> None:
    tree = parse(
        "import socket\nimport urllib.request\nfrom urllib.parse import quote\n"
        "from urllib import parse\nfrom http import client\nimport json\nfrom . import x\n"
    )

    assert network_imports(tree) == ["http.client", "socket", "urllib.request"]


def test_packages_are_recognised() -> None:
    assert in_package("shieldon/edge/edge_entry.py", "alerts", "edge")
    assert not in_package("shieldon/edges/x.py", "edge")


def test_stage_invokable_and_impure_classes_are_caught() -> None:
    tree = parse(
        "from typing import final\n"
        "import socket\n"
        "from shieldon.inspection.stage import Stage\n"
        "@final\n"
        "class A(Stage):\n"
        "    def __call__(self) -> None: ...\n"
        "class B: ...\n"
        "@final\n"
        "class C(module.DescribedStage): ...\n"
    )

    assert non_stage_classes(tree) == ["B"]
    assert non_invokable_classes(tree) == ["B", "C"]
    assert impure_imports(tree) == ["socket"]


def test_rule_sql_and_query_imports_are_caught() -> None:
    tree = parse(
        "import shieldon.storage.sql.rule_sql\n"
        "from shieldon.storage.sql.rule_sql import RuleSql\n"
        "from shieldon.storage.sql import rule_sql\n"
        "from shieldon.storage.sql import database\n"
        "import json\nfrom datetime import datetime\nfrom . import x\n"
    )

    assert rule_sql_imports(tree) == [
        "shieldon.storage.sql.rule_sql",
        "shieldon.storage.sql.rule_sql.RuleSql",
    ]
    assert non_query_imports(tree) == ["json"]
