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

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src" / "shieldon"
PACKAGE = "shieldon"
MIDDLEWARE = f"{PACKAGE}.middleware"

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
PRAGMA = re.compile(r"pragma:\s*no\s*cover", re.IGNORECASE)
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


def dynamic_imports(tree: ast.Module) -> list[str]:
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
            if name in DYNAMIC_IMPORTS:
                found.add(name)
    return sorted(found)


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
    if not in_middleware_package(name):
        assert middleware_imports(tree) == [], f"{name} imports {MIDDLEWARE}"


@pytest.mark.parametrize(("name", "tree"), list(modules()))
def test_no_dynamic_imports(name: str, tree: ast.Module) -> None:
    assert dynamic_imports(tree) == [], f"{name} imports dynamically, which the rules cannot see"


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
    )

    assert unjustified_pragmas(source) == [1, 3, 4]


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
