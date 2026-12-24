"""Apple の標準ツールだけで、私有領域の配布物の参照先を変更する。"""
from __future__ import annotations

import subprocess
from pathlib import Path

from macos_bottle_paths import installation_path, relative_load_path
from macos_macho import NativeImage, parse_image
from macos_tool_model import InventoryEntry, ProvenanceError, _sha


def _apple(args: list[str], base: Path) -> None:
    try:
        subprocess.run(
            args, check=True, capture_output=True, cwd=base,
            env={"HOME": str(base), "PATH": "/usr/bin:/bin"}, timeout=30,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ProvenanceError("Apple tool could not relocate or verify the isolated bottle") from exc


def _rewrite(owner: str, names: list[str], switch: str, args: list[str]) -> list[str]:
    result = []
    for name in names:
        expected = relative_load_path(owner, name)
        if name != expected and expected not in result:
            args.extend((switch, name, expected))
        result.append(expected)
    return result


def relocate(
    base: Path, owner: str, original: NativeImage, entry: InventoryEntry,
) -> InventoryEntry:
    path = installation_path(base, owner)
    if path.resolve(strict=True) != path or entry.kind != "file" or _sha(path.read_bytes()) != entry.value:
        raise ProvenanceError("relocation input does not match the authenticated Mach-O")
    args: list[str] = []
    dependencies = _rewrite(owner, original.dependencies, "-change", args)
    rpaths = _rewrite(owner, original.rpaths, "-rpath", args)
    if not args:
        return entry
    expected = NativeImage(dependencies, rpaths, original.install_name)
    path.chmod(0o600 | entry.mode)
    _apple(["/usr/bin/install_name_tool", *args, str(path)], base)
    _apple(["/usr/bin/codesign", "--force", "--sign", "-", str(path)], base)
    _apple(["/usr/bin/codesign", "--verify", "--strict", str(path)], base)
    content = path.read_bytes()
    if parse_image(content) != expected:
        raise ProvenanceError("relocated native library does not match its planned load paths")
    return InventoryEntry("file", entry.mode, _sha(content))
