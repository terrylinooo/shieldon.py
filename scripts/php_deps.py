"""Snapshot the dependency graph of the PHP Shieldon 3.x Core.

The stage plan in PORTING.md must follow the PHP dependency order: a file can
only be ported once everything it uses is ported, because each stage ends
with mypy --strict and 100% coverage green. ``tests/test_porting.py`` checks
the checklist's Stage column against the snapshot this script writes, so the
check also runs in CI, where the PHP repository is not available.

Regenerate after the PHP source changes::

    uv run python scripts/php_deps.py /path/to/shieldon > tests/data/php_core_deps.json

Edges come from ``use Shieldon\\...;`` lines, fully qualified names, classes of
the same namespace referenced by name (code and docblock types, not prose),
the Pest contract functions, and assets (JS/CSS/data files) named in a file.
"""

import json
import re
import sys
from pathlib import Path

USE = re.compile(r"^use\s+(?:function\s+|const\s+)?\\?(Shieldon\\[\w\\]+)", re.MULTILINE)
QUALIFIED = re.compile(r"\\?(Shieldon\\(?:Core|Tests)\\[\w\\]+)")
NAMESPACE = re.compile(r"^namespace\s+([\w\\]+);", re.MULTILINE)
LINE_COMMENT = re.compile(r"(?<![:\w])//.*$", re.MULTILINE)
BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
CONTRACT_FUNCTION = re.compile(r"^function\s+(\w+)\s*\(", re.MULTILINE)

ROOTS = ("src/Core", "tests/Core", "tests/Contracts")
NAMESPACE_ROOTS = {
    "Shieldon\\Core\\": "src/Core/",
    "Shieldon\\Tests\\Core\\": "tests/Core/",
}


def class_path(name: str) -> str | None:
    for prefix, folder in NAMESPACE_ROOTS.items():
        if name.startswith(prefix):
            return folder + name.removeprefix(prefix).replace("\\", "/") + ".php"
    return None


TYPE_TAG = re.compile(
    r"@(?:phpstan-|psalm-)?(?:param|return|var|throws|template|extends|implements)\b"
)


def tag_type(rest: str) -> str:
    """The type that follows a docblock tag, up to its description."""
    depth = 0
    for index, char in enumerate(rest.strip()):
        if char in "<{(":
            depth += 1
        elif char in ">})":
            depth -= 1
        elif depth == 0 and (char.isspace() or char == "$"):
            return rest.strip()[:index]
    return rest.strip()


def docblock_types(block: str) -> str:
    """Keep only the types of a docblock's tags: prose names classes it does not use."""
    types = []
    for line in block.splitlines():
        match = TYPE_TAG.search(line)
        if match:
            types.append(tag_type(line[match.end() :]))
    return "\n".join(types)


def code_of(source: str) -> str:
    source = BLOCK_COMMENT.sub(lambda m: docblock_types(m.group(0)), source)
    source = LINE_COMMENT.sub("", source)
    return "\n".join(
        line for line in source.splitlines() if not line.startswith(("use ", "namespace "))
    )


def graph(root: Path) -> dict[str, list[str]]:
    files = sorted(
        path.relative_to(root).as_posix()
        for folder in ROOTS
        for path in (root / folder).rglob("*")
        if path.is_file()
    )
    php = [name for name in files if name.endswith(".php")]
    assets = [name for name in files if not name.endswith(".php")]
    known = set(files)
    contracts = {
        function: name
        for name in php
        if name.startswith("tests/Contracts/")
        for function in CONTRACT_FUNCTION.findall((root / name).read_text(encoding="utf-8"))
    }

    deps: dict[str, list[str]] = {}
    for name in files:
        found: set[str] = set()
        if name in php:
            source = (root / name).read_text(encoding="utf-8")
            code = code_of(source)
            for match in USE.findall(source) + QUALIFIED.findall(code):
                target = class_path(match)
                if target in known:
                    found.add(target)
            folder = name.rsplit("/", 1)[0]
            if NAMESPACE.search(source):
                for sibling in php:
                    head, _, stem = sibling.rpartition("/")
                    if head == folder and re.search(rf"\b{stem.removesuffix('.php')}\b", code):
                        found.add(sibling)
            for function, contract in contracts.items():
                if re.search(rf"\b{function}\s*\(", code):
                    found.add(contract)
            for asset in assets:
                if Path(asset).name in source:
                    found.add(asset)
            if name.endswith("Http/EdgeRanges.php"):
                found |= {other for other in php if other.startswith("src/Core/Http/EdgeRanges/")}
        found.discard(name)
        deps[name] = sorted(found)
    return deps


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        sys.stderr.write("usage: php_deps.py PHP_REPOSITORY_ROOT\n")
        return 2
    sys.stdout.write(json.dumps(graph(Path(argv[1])), indent=1, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
