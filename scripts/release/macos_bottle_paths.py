"""Homebrew の配布時のパスを公式インベントリの名前空間へ写す。"""
from __future__ import annotations

import os
from pathlib import Path, PurePosixPath

from macos_macho import NativeImage
from macos_tool_model import CELLAR, InventoryEntry, ProvenanceError

PREFIX = "/opt/homebrew"
TOKENS = {"@@HOMEBREW_PREFIX@@": PREFIX, "@@HOMEBREW_CELLAR@@": CELLAR}


def logical_path(path: str) -> str:
    if not path.startswith("@@"):
        return path
    token, _, tail = path.partition("/")
    if (token not in TOKENS or any(x in {"", ".", ".."} for x in tail.split("/"))
            or "\\" in tail or "\x00" in tail or "@@" in tail):
        raise ProvenanceError("unsupported Homebrew relocation path")
    return TOKENS[token] + "/" + tail


def logical_image(image: NativeImage) -> NativeImage:
    return NativeImage(
        [logical_path(name) for name in image.dependencies],
        [logical_path(name) for name in image.rpaths],
        logical_path(image.install_name) if image.install_name else None,
    )


def linked_libraries(
    files: dict[str, InventoryEntry], natives: dict[str, NativeImage],
) -> dict[str, InventoryEntry]:
    links: dict[str, InventoryEntry] = {}
    for image in natives.values():
        for name in image.dependencies:
            if not name.startswith(PREFIX + "/lib/") or name in links:
                continue
            leaf = PurePosixPath(name).name
            matches = []
            for path in files:
                if not path.startswith(CELLAR + "/"):
                    continue
                parts = path.removeprefix(CELLAR + "/").split("/")
                if len(parts) == 4 and parts[-2:] == ["lib", leaf]:
                    matches.append(path)
            if len(matches) != 1 or name != PREFIX + "/lib/" + leaf or name in files:
                raise ProvenanceError("Homebrew global library must resolve to exactly one bottle")
            links[name] = InventoryEntry("symlink", 0, matches[0])
    return links


def installation_path(base: Path, path: str) -> Path:
    tail = path.removeprefix(PREFIX + "/")
    if tail == path or any(x in {"", ".", ".."} for x in tail.split("/")):
        raise ProvenanceError("physical installation path is outside the private prefix")
    return base / tail


def relative_load_path(owner: str, name: str) -> str:
    logical = logical_path(name)
    if logical == name:
        return name
    return "@loader_path/" + os.path.relpath(logical, PurePosixPath(owner).parent)
