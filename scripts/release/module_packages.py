"""配布済みの依存と、KRRがこれから配布するパッケージの検査入口。"""
from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

from freshness_metadata import cargo_metadata
from module_asset_provenance import owner_directory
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


def runtime_files() -> list[str]:
    return subprocess.check_output(
        ["cargo", "package", "-p", "katana-render-runtime", "--locked", "--allow-dirty", "--list"],
        cwd=ROOT, text=True,
    ).splitlines()


def verify_installed(name: str, directory: Path) -> None:
    files = {p.relative_to(directory).as_posix() for p in directory.rglob("*") if p.is_file()}

    def read(path: str) -> bytes:
        source = directory / path
        if path not in files or source.is_symlink() or not source.resolve().is_relative_to(directory.resolve()):
            raise ValueError(f"missing or invalid resource in {name}: {path}")
        return source.read_bytes()

    verify_owner(ROOT, name, files, read)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("group", choices=[*GROUPS, "all", *SOURCE_ROOTS])
    group = parser.parse_args().group
    metadata = cargo_metadata(ROOT)
    if group in SOURCE_ROOTS:
        print(owner_directory(ROOT, metadata, SOURCE_ROOTS[group]))
        return
    verify_runtime(runtime_files())
    selected = [group] if group != "all" else list(GROUPS)
    for key in selected:
        for name in GROUPS[key]:
            verify_installed(name, owner_directory(ROOT, metadata, name))
            print(f"verified {name} assets")


if __name__ == "__main__":
    main()
