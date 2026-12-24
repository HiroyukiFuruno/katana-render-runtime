"""検証済みの Homebrew アーカイブを command ごとに検査できる実配置へ変換する。"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import io
from pathlib import Path
import tarfile

from macos_bottle_paths import installation_path
from macos_bottle_relocation import relocate
from macos_graphviz_launcher import launch_script
from macos_installed_tools import _verify_entry, _verify_tree
from macos_macho import NativeImage
from macos_tool_model import HostToolProof, InventoryEntry, ProvenanceError, StagedGraphviz, _sha


def extract_bottle(base: Path, archive: bytes, digest: str) -> None:
    # _archive_inventory がパス、リンク、権限、展開量を検査した同一のバイト列だけを使用する。
    if _sha(archive) != digest:
        raise ProvenanceError("bottle changed after inventory validation")
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as package:
        package.extractall(base / "Cellar", filter="data")


def _private_entries(base: Path, proof: HostToolProof) -> dict[str, InventoryEntry]:
    result: dict[str, InventoryEntry] = {}
    for name, entry in proof.graphviz_files.items():
        path = installation_path(base, name)
        if entry.kind == "symlink":
            target = installation_path(base, entry.value)
            if not name.startswith("/opt/homebrew/Cellar/"):
                path.parent.mkdir(exist_ok=True)
                path.symlink_to(target)
            entry = InventoryEntry("symlink", 0, str(target))
        elif entry.kind == "installer-metadata" and not path.exists():
            # pour は行わないため、インストーラが後から書く receipt は生成されない。
            continue
        result[str(path)] = entry
    return result


def _reject_external_prefix(image: NativeImage) -> None:
    for path in (*image.dependencies, *image.rpaths):
        if path.startswith("/opt/homebrew/"):
            raise ProvenanceError("isolated Graphviz cannot load host Homebrew libraries")


def install_graphviz(base: Path, proof: HostToolProof, images: dict[str, NativeImage]) -> StagedGraphviz:
    if not proof.relocatable or base.resolve(strict=True) != base:
        raise ProvenanceError("untrusted or unsupported isolated Homebrew installation")
    files = _private_entries(base, proof)
    _verify_tree(base, {Path(p) for p in files})
    for raw, entry in files.items():
        _verify_entry(Path(raw), entry, Path(entry.value) if entry.kind == "symlink" else None)

    def prepare(name: str) -> tuple[str, InventoryEntry]:
        _reject_external_prefix(images[name])
        path = str(installation_path(base, name))
        return path, relocate(base, name, images[name], files[path])

    # 実行対象はdotとライブラリ（遅延ロードするプラグインを含む）。他のCLIは配布時のまま照合する。
    targets = [n for n in images if n == proof.dot_path or "/lib/" in n or n.endswith((".dylib", ".so"))]
    with ThreadPoolExecutor(max_workers=3) as pool:
        updates = list(pool.map(prepare, targets))
    files.update(updates)
    launcher = base / "dot"
    content = launch_script(base, proof)
    with launcher.open("xb") as stream:
        stream.write(content)
    launcher.chmod(0o700)
    files[str(launcher)] = InventoryEntry("file", 0o100, _sha(content))
    return StagedGraphviz(base, files)
