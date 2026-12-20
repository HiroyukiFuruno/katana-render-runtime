"""配布済みの依存と、KRRがこれから配布するパッケージの検査入口。"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from freshness_metadata import cargo_metadata
from html_diagnostic_sources import diagnostic_sources
from module_asset_package import verify_assets
from module_asset_provenance import owner_directory
from module_mathjax_sources import MATHJAX, mathjax_sources
from module_mermaid_sources import MERMAID, mermaid_sources
from module_package_contract import BUNDLES, verify_owner, verify_runtime
from module_svg_provenance import ENGINE

ROOT = Path(__file__).resolve().parents[2]
HTML = "katana-render-html"
SOURCE_ROOTS = {"html-root": HTML, "svg-root": ENGINE}
GROUPS = {
    "html": [HTML],
    "bundles": list(BUNDLES),
    "plantuml": ["katana-render-plantuml"],
}


def package_files(package: str) -> list[str]:
    return subprocess.check_output(
        ["cargo", "package", "-p", package, "--locked", "--allow-dirty", "--list"],
        cwd=ROOT, encoding="utf-8",
    ).splitlines()


def verify_installed(name: str, directory: Path) -> None:
    files = {p.relative_to(directory).as_posix() for p in directory.rglob("*") if p.is_file()}

    def read(path: str) -> bytes:
        source = directory / path
        if path not in files or source.is_symlink() or not source.resolve().is_relative_to(directory.resolve()):
            raise ValueError(f"missing or invalid resource in {name}: {path}")
        return source.read_bytes()

    verify_owner(ROOT, name, files, read)
    if name == HTML:
        diagnostic_sources(ROOT, directory)
    if name == MATHJAX:
        mathjax_sources(ROOT, directory)
    if name == MERMAID:
        mermaid_sources(ROOT, directory)


def asset_sources(metadata: dict[str, object]) -> dict[str, str]:
    sources: dict[str, str] = {}
    for name in [*BUNDLES, *GROUPS["plantuml"]]:
        directory = owner_directory(ROOT, metadata, name)
        relative = "plantuml_renderer/asset.rs" if name == "katana-render-plantuml" else "runtime_assets.rs"
        source = directory / "src/markdown" / relative
        if not source.is_file() or source.is_symlink() or source.resolve() != source:
            raise ValueError(f"invalid runtime asset source in {name}")
        sources[name] = source.read_text(encoding="utf-8")
    return sources


def write_directory(directory: Path) -> None:
    sys.stdout.buffer.write(f"{directory}\n".encode())


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("group", choices=[*GROUPS, "assets", "all", "asset-sources", "html-sources", "mermaid-sources", "mathjax-sources", *SOURCE_ROOTS])
    group = parser.parse_args().group
    metadata = cargo_metadata(ROOT)
    if group in {"mermaid-sources", "mathjax-sources"}:
        name, read_sources = (
            (MERMAID, mermaid_sources) if group == "mermaid-sources" else (MATHJAX, mathjax_sources)
        )
        directory = owner_directory(ROOT, metadata, name)
        print(json.dumps({"directory": str(directory), "digests": read_sources(ROOT, directory)}))
        return
    if group == "asset-sources":
        print(json.dumps(asset_sources(metadata)))
        return
    if group in {"html-root", "html-sources"}:
        directory = owner_directory(ROOT, metadata, HTML)
        sources = diagnostic_sources(ROOT, directory)
        if group == "html-sources":
            proof = json.loads((ROOT / "docs/release/module-proofs.json").read_bytes())["crates"][HTML]
            print(json.dumps({"version": proof["version"], "checksum": proof["checksum"], "sources": sources}))
        else:
            write_directory(directory)
        return
    if group in SOURCE_ROOTS:
        write_directory(owner_directory(ROOT, metadata, SOURCE_ROOTS[group]))
        return
    runtime = package_files("katana-render-runtime")
    verify_runtime(runtime)
    if group in {"assets", "all"}:
        verify_assets(runtime, package_files("katana-render-runtime-assets"))
    selected = [group] if group != "all" else list(GROUPS)
    for key in selected:
        owners = ["katana-render-mermaid"] if key == "assets" else GROUPS[key]
        for name in owners:
            verify_installed(name, owner_directory(ROOT, metadata, name))
            print(f"verified {name} assets")


if __name__ == "__main__":
    main()
