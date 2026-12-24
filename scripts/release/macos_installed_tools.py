from __future__ import annotations

import hashlib
import stat
from pathlib import Path

from macos_archive_inventory import MAX_ENTRIES, MAX_FILE_BYTES
from macos_tool_model import CELLAR, MAX_METADATA_BYTES, HostToolProof, InventoryEntry, ProvenanceError

def _installed_digest(path: Path) -> str:
    result = hashlib.sha256()
    consumed = 0
    with path.open("rb") as source:
        while True:
            content = source.read(1024 * 1024)
            if not content:
                return result.hexdigest()
            consumed += len(content)
            if consumed > MAX_FILE_BYTES:
                raise ProvenanceError("installed host tool file exceeds its byte bound")
            result.update(content)


def _verify_entry(path: Path, entry: InventoryEntry, target: Path | None = None) -> None:
    try:
        metadata = path.lstat()
        if entry.kind == "file":
            if (not stat.S_ISREG(metadata.st_mode) or metadata.st_mode & 0o7000
                    or metadata.st_mode & 0o111 != entry.mode
                    or metadata.st_size > MAX_FILE_BYTES or _installed_digest(path) != entry.value):
                raise ProvenanceError("installed host tool differs from authenticated archive bytes")
        elif entry.kind == "symlink":
            if (not stat.S_ISLNK(metadata.st_mode) or metadata.st_mode & 0o7000
                    or target is None or path.resolve(strict=True) != target.resolve(strict=True)):
                raise ProvenanceError("installed host tool link differs from authenticated archive")
        elif entry.kind == "installer-metadata":
            if (not stat.S_ISREG(metadata.st_mode) or metadata.st_mode & 0o7111
                    or metadata.st_size > MAX_METADATA_BYTES):
                raise ProvenanceError("installer metadata is executable, special, or oversized")
        else:
            raise ProvenanceError("installed host tool inventory kind is unsupported")
    except OSError as exc:
        raise ProvenanceError("authenticated host tool file is unavailable") from exc


def _verify_tree(root: Path, expected: set[Path]) -> None:
    try:
        if root.is_symlink() or not root.is_dir():
            raise ProvenanceError("authenticated host tool installation root is unsupported")
        actual: set[Path] = set()
        pending = [root]
        count = 0
        while pending:
            directory = pending.pop()
            for child in directory.iterdir():
                count += 1
                if count > MAX_ENTRIES:
                    raise ProvenanceError("installed host tool tree exceeds its entry bound")
                metadata = child.lstat()
                if stat.S_ISDIR(metadata.st_mode):
                    if metadata.st_mode & 0o5000:
                        raise ProvenanceError("installed host tool directory has privileged mode")
                    pending.append(child)
                else:
                    actual.add(child)
        if actual != expected:
            raise ProvenanceError("installed host tool tree contains missing or unclassified files")
    except OSError as exc:
        raise ProvenanceError("authenticated host tool installation tree is unavailable") from exc


def verify_installed_host_tools(proof: HostToolProof, java_home: Path) -> None:
    # WHY: inventoryだけ一致しても親directoryのsymlinkで別treeを選べるため、実配置を先に固定する。
    try:
        java_home = java_home.resolve(strict=True)
        if not java_home.is_absolute() or not java_home.is_dir():
            raise ProvenanceError("selected Java home is unavailable")
        if proof.staged is not None:
            installation = proof.staged
            if installation.base.resolve(strict=True) != installation.base or not proof.relocatable:
                raise ProvenanceError("invalid private Graphviz installation")
            _verify_tree(installation.base, {Path(p) for p in installation.files})
            graphviz_files = installation.files
            graphviz_roots: list[Path] = []
        elif proof.relocatable:
            raise ProvenanceError("relocatable Graphviz requires an isolated installation")
        else:
            graphviz_files = proof.graphviz_files
            graphviz_roots = [Path(CELLAR) / item["name"] / item["version"] for item in proof.identities["graphviz"]]
        for root in graphviz_roots:
            if root.resolve(strict=True) != root:
                raise ProvenanceError("Graphviz installation ancestry contains an unsupported link")
            expected = {Path(path) for path in proof.graphviz_files if path.startswith(str(root) + "/")}
            _verify_tree(root, expected)
        _verify_tree(java_home, {java_home / path for path in proof.java_files})
        for raw_path, entry in graphviz_files.items():
            _verify_entry(Path(raw_path), entry, Path(entry.value) if entry.kind == "symlink" else None)
        for relative, entry in proof.java_files.items():
            _verify_entry(java_home / relative, entry, java_home / entry.value if entry.kind == "symlink" else None)
    except (OSError, KeyError, TypeError) as exc:
        raise ProvenanceError("installed host tool provenance is incomplete") from exc
