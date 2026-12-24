"""Check renderer-owned assets against the actual Cargo dependency and its proof."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from freshness_metadata import _runtime_metadata
from freshness_model import Package
from module_svg_provenance import (
    REGISTRY, _list, _lock_entry, _normal_dependency, _object, _package,
    _resolved_dependency, _source_history, verify_registry_requirement,
)

OWNED = {
    "mermaid": ("katana-render-mermaid", "12.3.0-krr.pr6823.1", "mermaid.min.js"),
    "mermaid-zenuml": ("katana-render-mermaid", "1.0.1", "mermaid-zenuml.min.js"),
    "zenuml-core": ("katana-render-mermaid", "4.15.2", "zenuml.js"),
    "drawio": ("katana-render-drawio", "32.8.0", "drawio.min.js"),
}


def owner_directory(root: Path, metadata: dict[str, object], name: str) -> Path:
    runtime, node = _runtime_metadata(metadata)
    proof = _object(json.loads((root / "docs/release/module-proofs.json").read_bytes()), "module proofs")
    row = _object(_object(proof.get("crates"), "crates").get(name), name)
    version = row.get("version")
    if not isinstance(version, str):
        raise ValueError(f"missing owner version: {name}")
    verify_registry_requirement(_normal_dependency(runtime.get("dependencies"), name), version)
    edge = _resolved_dependency(node, name, version)
    owner = _package(_list(metadata.get("packages"), "packages"), name, version)
    if owner.get("source") != REGISTRY or owner.get("id") != edge.get("pkg"):
        raise ValueError(f"unexpected resolved owner: {name}")
    if _lock_entry(root, name, version)["checksum"] != row.get("checksum") or _source_history(owner) != row.get("source_sha"):
        raise ValueError(f"asset owner differs from module proof: {name}")
    return Path(str(owner["manifest_path"])).parent


def verify_asset(root: Path, directory: Path, kind: str, version: str) -> None:
    _, path_version, filename = OWNED[kind]
    if version != path_version.split("-")[0]:
        raise ValueError(f"runtime asset version differs from owner: {kind}")
    relative = Path("vendor", kind, path_version, filename)
    local = root / "crates/katana-render-runtime" / relative
    shipped = directory / relative
    if kind == "drawio":
        # Draw.io は生成入力の代わりに、その SHA と生成済み資産を配布する。
        shipped = shipped.with_suffix(".js.sha256")
        expected = f"{hashlib.sha256(local.read_bytes()).hexdigest()}  {filename}\n".encode()
    else:
        expected = local.read_bytes()
    if shipped.is_symlink() or local.is_symlink() or not expected or shipped.read_bytes() != expected:
        raise ValueError(f"runtime asset differs from published owner: {kind}")


def direct_assets(root: Path, metadata: dict[str, object], assets: list[Package]) -> list[Package]:
    if not (root / "docs/release/module-proofs.json").exists():
        if any(isinstance(p, dict) and p.get("name") in {v[0] for v in OWNED.values()}
               for p in _list(metadata.get("packages"), "packages")):
            raise ValueError("missing asset ownership proofs")
        return assets
    remaining = []
    seen = set()
    directories: dict[str, Path] = {}
    for item in assets:
        kind = item.name.partition("|")[0]
        if kind not in OWNED:
            remaining.append(item)
            continue
        owner = OWNED[kind][0]
        if owner not in directories:
            directories[owner] = owner_directory(root, metadata, owner)
        verify_asset(root, directories[owner], kind, item.current)
        seen.add(kind)
    if seen != set(OWNED):
        raise ValueError("incomplete renderer asset catalog")
    return remaining
