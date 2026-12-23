"""PanelAssets: the built frontend, as Vite's manifest names it."""

import json
from pathlib import Path

import pytest

from shieldon.panel.assets import BUILD, PanelAssets


def test_reads_the_bundled_build() -> None:
    assets = PanelAssets()
    manifest = json.loads((BUILD / "manifest.json").read_text(encoding="utf-8"))
    entry = manifest["src/main.tsx"]

    assert assets.script() == entry["file"]
    assert assets.styles() == entry["css"]

    script = assets.get(entry["file"])

    assert script is not None
    assert script.content_type == "text/javascript; charset=utf-8"
    assert script.cache_control == "public, max-age=31536000, immutable"
    assert script.body == (BUILD / entry["file"]).read_bytes()

    style = assets.get(entry["css"][0])

    assert style is not None
    assert style.content_type == "text/css; charset=utf-8"

    for icon, kind in [
        (PanelAssets.VECTOR_ICON, "image/svg+xml"),
        (PanelAssets.ICON, "image/png"),
        (PanelAssets.TOUCH_ICON, "image/png"),
    ]:
        asset = assets.get(icon)
        assert asset is not None
        assert (asset.content_type, asset.cache_control) == (kind, "public, max-age=86400")


@pytest.mark.parametrize(
    "name",
    [
        "manifest.json",
        "../assets.py",
        "assets/../favicon.svg",
        "/favicon.svg",
        "",
        "assets",
        "nope",
    ],
)
def test_serves_only_the_built_files_by_their_names(name: str) -> None:
    assert PanelAssets().get(name) is None


def test_serves_an_unknown_type_as_bytes(tmp_path: Path) -> None:
    (tmp_path / "notes.txt").write_text("x")
    (tmp_path / "LICENSE").write_text("x")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "deep").mkdir()
    (tmp_path / "assets" / "deep" / "a.WOFF2").write_bytes(b"font")

    assets = PanelAssets(tmp_path)

    assert [assets.get(name).content_type for name in ["notes.txt", "LICENSE"]] == [  # type: ignore[union-attr]
        "application/octet-stream",
        "application/octet-stream",
    ]
    assert assets.get("assets/deep/a.WOFF2") is not None
    assert assets.get("assets/deep/a.WOFF2").content_type == "font/woff2"  # type: ignore[union-attr]


def test_serves_nothing_without_a_build(tmp_path: Path) -> None:
    assets = PanelAssets(tmp_path / "missing")

    assert assets.script() is None
    assert assets.get("favicon.svg") is None


@pytest.mark.parametrize(
    "manifest",
    [
        None,
        "not json",
        "[]",
        "{}",
        '{"src/main.tsx": []}',
        '{"src/main.tsx": {"file": 1}}',
    ],
)
def test_has_no_entry_without_a_manifest_that_names_it(
    tmp_path: Path, manifest: str | None
) -> None:
    if manifest is not None:
        (tmp_path / "manifest.json").write_text(manifest)

    assets = PanelAssets(tmp_path)

    assert assets.script() is None
    assert assets.styles() == []


def test_keeps_only_the_stylesheets_that_are_names(tmp_path: Path) -> None:
    (tmp_path / "manifest.json").write_text(
        '{"src/main.tsx": {"file": "assets/main.js", "css": ["assets/a.css", 3]}}'
    )
    (tmp_path / "other.json").write_text('{"src/main.tsx": {"file": "x.js", "css": "a.css"}}')

    assert PanelAssets(tmp_path).styles() == ["assets/a.css"]
    (tmp_path / "manifest.json").write_text('{"src/main.tsx": {"file": "x.js", "css": "a.css"}}')
    assert PanelAssets(tmp_path).styles() == []
