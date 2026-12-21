"""ReleaseTest.php: what a release must agree on before it is tagged.

PHP checks the changelog against ``Firewall::VERSION`` and that every class
composer.json suggests exists. Python has no suggested packages (there are
no optional dependencies), so the second case checks what plays that part
here: every ``shieldon`` module and name the README and the docs import
exists, so no example sends a user to code that is not there.
"""

import ast
import importlib
import re
import tomllib
from pathlib import Path

import pytest

import shieldon
from shieldon.firewall import Firewall

ROOT = Path(__file__).resolve().parent.parent
DOCUMENTS = sorted([ROOT / "README.md", *(ROOT / "docs" / "guide").glob("*.md")])
CODE = re.compile(r"^```python\n(.*?)^```", re.MULTILINE | re.DOTALL)
# Where the README's links point: PyPI shows it as the project page, where a
# relative link resolves against pypi.org and finds nothing.
REPOSITORY = "https://github.com/terrylinooo/shieldon.py"
REPOSITORY_FILE = re.compile(re.escape(REPOSITORY) + r"/(?:blob|tree)/main/([^)#\s\"]+)")


def test_names_the_release_the_changelog_lists_last() -> None:
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    match = re.search(r"^## \[(\d+\.\d+\.\d+)\]", changelog, re.MULTILINE)
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]

    assert match is not None
    assert match[1] == Firewall.VERSION == shieldon.__version__ == project["version"]


def shieldon_imports(code: str) -> list[tuple[str, str | None]]:
    """Every ``shieldon`` module a block of code imports, with each name it takes from it."""
    found: list[tuple[str, str | None]] = []

    for node in ast.walk(ast.parse(code)):
        if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "shieldon":
            found.extend((node.module or "", alias.name) for alias in node.names)
        elif isinstance(node, ast.Import):
            found.extend(
                (alias.name, None) for alias in node.names if alias.name.split(".")[0] == "shieldon"
            )

    return found


def test_finds_every_form_of_import() -> None:
    code = (
        "from shieldon.a import (\n    B,\n    C,\n)\nimport shieldon.d, os\nfrom os import path\n"
    )

    assert shieldon_imports(code) == [
        ("shieldon.a", "B"),
        ("shieldon.a", "C"),
        ("shieldon.d", None),
    ]


def test_documents_only_imports_that_exist() -> None:
    imports = [
        (document.name, module, name)
        for document in DOCUMENTS
        for code in CODE.findall(document.read_text(encoding="utf-8"))
        for module, name in shieldon_imports(code)
    ]

    assert len(imports) > 20, "the docs show how to wire the firewall"

    for document, module, name in imports:
        imported = importlib.import_module(module)
        assert name is None or hasattr(imported, name), f"{document}: {module}.{name}"


def test_links_the_readme_absolutely_for_the_pypi_page() -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    relative = re.findall(r"\]\(((?!https?://|#)[^)]+)\)", text)

    assert relative == [], "PyPI resolves relative links against pypi.org"
    assert REPOSITORY_FILE.search(text) is not None


def test_points_the_project_urls_at_this_repository() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    urls: dict[str, str] = project["urls"]

    assert {"Homepage", "Documentation", "Source", "Issues", "Changelog"} <= urls.keys()
    assert all(url.startswith(REPOSITORY) for url in urls.values())

    for url in urls.values():
        match = REPOSITORY_FILE.fullmatch(url)
        assert match is None or (ROOT / match[1]).exists(), url


@pytest.mark.parametrize("document", DOCUMENTS, ids=lambda path: path.name)
def test_documents_link_to_files_that_exist(document: Path) -> None:
    text = document.read_text(encoding="utf-8")

    for target in re.findall(r"\]\(((?!https?://|#)[^)#\s]+)(?:#[^)]*)?\)", text):
        assert (document.parent / target).exists(), f"{document.name} links to {target}"

    for target in REPOSITORY_FILE.findall(text):
        assert (ROOT / target).exists(), f"{document.name} links to {target}"
