"""分離後の統合テストに使う依存を、公開元と製品の実際の解決結果に照合する。"""
from __future__ import annotations

import tomllib
from pathlib import Path

from html_performance_harness_dependency_closure import (
    PackageId, PackageRecord, _graph, _harness_closure, _name_index, _raw_packages, _resolved_graph,
)

RUNTIME = "katana-render-runtime"
HTML = "katana-render-html"
REGISTRY = "registry+https://github.com/rust-lang/crates.io-index"
HARNESS = Path("scripts/html/performance-harness/Cargo.toml")
Graph = dict[PackageId, PackageRecord]


def has_html_owner(root: Path) -> bool:
    manifest = root / "crates" / RUNTIME / "Cargo.toml"
    if not manifest.exists():
        return False
    dependencies = tomllib.loads(manifest.read_text(encoding="utf-8")).get("dependencies", {})
    return HTML in dependencies


def _unique(graph: Graph, name: str, source: str | None) -> PackageId:
    matches = [key for key in graph if key[0] == name and key[2] == source]
    if len(matches) != 1:
        raise ValueError(f"missing or ambiguous {name} in Cargo.lock")
    return matches[0]


def _verify_sdk(parent: bytes, product: Graph, graph: Graph, harness: PackageId) -> PackageId:
    baseline = (RUNTIME, "0.4.23", REGISTRY)
    original = _raw_packages(parent).get(baseline)
    candidate = _unique(product, RUNTIME, None)
    expected = {baseline, candidate}
    if {key for key in graph if key[0] == RUNTIME} != expected or not expected.issubset(graph[harness][1]):
        raise ValueError("harness runtime arms differ from the reference and product")
    if original is None or not original[0] or original[0] != graph[baseline][0]:
        raise ValueError("harness baseline checksum differs from the immutable parent")
    owner = _unique(product, HTML, REGISTRY)
    if {key for key in graph if key[0] == HTML} != {owner}:
        raise ValueError("HTML owner differs from the product")
    for packages in (product, graph):
        if owner not in packages[candidate][1] or packages[owner][0] != product[owner][0]:
            raise ValueError("HTML owner checksum or runtime edge differs")
    return owner


def verify_integrated_locks(parent: bytes, root_lock: bytes, harness_lock: bytes) -> None:
    raw = _raw_packages(root_lock)
    product = _resolved_graph(raw, _name_index(raw))
    graph, harness = _graph(harness_lock)
    owner = _verify_sdk(parent, product, graph, harness)
    _, old_roots, _ = _harness_closure(parent)
    _, roots, closure = _harness_closure(harness_lock)
    if sorted(key[0] for key in old_roots) != sorted(key[0] for key in roots):
        raise ValueError("harness direct dependency names changed")
    # 現行版の全計測依存を本体と照合する。featureの違いでCargoの有効な辺は増減する。
    for key, (checksum, _) in closure.items():
        if key[2] != REGISTRY or not checksum or checksum == "0" * 64:
            raise ValueError(f"unverified harness dependency: {key[0]}")
        if key not in product or product[key][0] != checksum:
            raise ValueError(f"harness dependency differs from product: {key[0]}")
    for name in ("image", "url"):
        dependency = _unique(product, name, REGISTRY)
        if dependency not in roots or any(dependency not in g[owner][1] for g in (graph, product)):
            raise ValueError(f"capture dependency missing from HTML owner or harness: {name}")
