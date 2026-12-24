from __future__ import annotations

import hashlib
from pathlib import Path

from integrated_harness import has_html_owner, verify_integrated_locks

from freshness_policy import (
    KRR_SKRIFA_MANIFEST,
)
from freshness_metadata import (
    _runtime_metadata,
    _load_manifest_payload,
)
from freshness_loader import (
    verify_utf8_iter_retention,
    load_pinned_parent_lock,
    _harness_closure,
    verify_harness_closure,
    retention_plan,
    verify_retained_packages,
)


KRR_SKIA_TARGET = 'cfg(any(target_os = "macos", target_os = "linux", target_os = "windows"))'


def _verified_skia_hold(root: Path, metadata: dict[str, object]) -> bool:
    """認証されたKRRのSkia依存だけを性能上の保留候補にする。"""
    try:
        runtime, node = _runtime_metadata(metadata)
    except ValueError:
        return False
    manifest = runtime.get("manifest_path")
    if not isinstance(manifest, str) or Path(manifest).resolve() != (root / KRR_SKRIFA_MANIFEST).resolve():
        return False
    dependencies, edges, packages = runtime.get("dependencies"), node.get("deps"), metadata.get("packages")
    if not isinstance(dependencies, list) or not isinstance(edges, list) or not isinstance(packages, list):
        return False
    target = KRR_SKIA_TARGET
    registry = "registry+https://github.com/rust-lang/crates.io-index"
    direct = [d for d in dependencies if isinstance(d, dict) and d.get("name") == "skia-safe"
              and d.get("rename") is None and d.get("kind") is None and d.get("target") == target]
    resolved = [d for d in edges if isinstance(d, dict) and d.get("name") == "skia_safe"
                and d.get("dep_kinds") == [{"kind": None, "target": target}]]
    if len(direct) != 1 or len(resolved) != 1:
        return False
    if direct[0].get("req") != "=0.156.0" or direct[0].get("source") != registry:
        return False
    matches = [p for p in packages if isinstance(p, dict) and p.get("id") == resolved[0].get("pkg")]
    return (len(matches) == 1 and matches[0].get("name") == "skia-safe"
            and matches[0].get("version") == "0.156.0" and matches[0].get("source") == registry)


def _verified_ast_lint_hold(root: Path, metadata: dict[str, object]) -> bool:
    """既知の検査回帰に対し、実際のlinter依存だけを保留する。"""
    packages, members, resolve = metadata.get("packages"), metadata.get("workspace_members"), metadata.get("resolve")
    if not isinstance(packages, list) or not isinstance(members, list) or not isinstance(resolve, dict):
        return False
    nodes = resolve.get("nodes")
    if not isinstance(nodes, list):
        return False
    workspace = [p for p in packages if isinstance(p, dict) and p.get("id") in members]
    if len(workspace) != len(members) or any(not isinstance(p.get("dependencies"), list) for p in workspace):
        return False
    owners = [p for p in workspace if any(isinstance(d, dict) and d.get("name") == "katana-ast-lint"
                                           for d in p["dependencies"])]
    if len(owners) != 1:
        return False
    owner = owners[0]
    manifest = owner.get("manifest_path")
    if (owner.get("name") != "kdr-linter" or owner.get("source") is not None
            or not isinstance(manifest, str)
            or Path(manifest).resolve() != (root / "crates/kdr-linter/Cargo.toml").resolve()):
        return False
    declaration = _load_manifest_payload(root, Path(manifest)).get("dependencies")
    if not isinstance(declaration, dict) or declaration.get("katana-ast-lint") != {"workspace": True}:
        return False
    registry = "registry+https://github.com/rust-lang/crates.io-index"
    direct = [d for d in owner["dependencies"] if isinstance(d, dict) and d.get("name") == "katana-ast-lint"]
    if (len(direct) != 1 or direct[0].get("rename") is not None or direct[0].get("kind") is not None
            or direct[0].get("target") is not None or direct[0].get("req") != "=0.5.3"
            or direct[0].get("source") != registry):
        return False
    owner_nodes = [n for n in nodes if isinstance(n, dict) and n.get("id") == owner.get("id")]
    if len(owner_nodes) != 1 or not isinstance(owner_nodes[0].get("deps"), list):
        return False
    edges = [e for e in owner_nodes[0]["deps"] if isinstance(e, dict) and e.get("name") == "katana_ast_lint"]
    if len(edges) != 1 or edges[0].get("dep_kinds") != [{"kind": None, "target": None}]:
        return False
    resolved = [p for p in packages if isinstance(p, dict) and p.get("id") == edges[0].get("pkg")]
    return (len(resolved) == 1 and resolved[0].get("name") == "katana-ast-lint"
            and resolved[0].get("version") == "0.5.3" and resolved[0].get("source") == registry)


def _verified_harness_nix_retention(root: Path) -> bool:
    if has_html_owner(root):
        return False
    lock = root / "scripts/html/performance-harness/Cargo.lock"
    if lock.is_symlink() or not lock.is_file():
        raise ValueError("HTML performance harness Cargo.lock is unavailable")
    parent = load_pinned_parent_lock(root)
    current = lock.read_bytes()
    verify_harness_closure(parent, current, hashlib.sha256(parent).hexdigest())
    _, roots, _ = _harness_closure(current)
    nix = [item for item in roots if item[0] == "nix"]
    return nix == [("nix", "0.31.3", "registry+https://github.com/rust-lang/crates.io-index")]


def verify_current_utf8_iter_retention(root: Path) -> None:
    paths = (root / "Cargo.lock", root / "scripts/html/performance-harness/Cargo.lock")
    if any(path.is_symlink() or not path.is_file() for path in paths):
        raise ValueError("root or HTML harness Cargo.lock is unavailable")
    parent_lock = load_pinned_parent_lock(root)
    root_lock, harness_lock = paths[0].read_bytes(), paths[1].read_bytes()
    if has_html_owner(root):
        verify_integrated_locks(parent_lock, root_lock, harness_lock)
        return
    verify_retained_packages(parent_lock, (root_lock, harness_lock), retention_plan(parent_lock))
    verify_utf8_iter_retention(root_lock, harness_lock, parent_lock)
