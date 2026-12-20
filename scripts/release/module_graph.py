"""Compare the documented production graph with the actual resolved Cargo graph."""
import json
import re
import tomllib
from graphlib import TopologicalSorter
from pathlib import Path
from typing import Any

from freshness_metadata import cargo_metadata
from module_proof import object_value

ROOT = Path(__file__).resolve().parents[2]
RUNTIME = "katana-render-runtime"
CLI = f"{RUNTIME}-cli"
ASSETS = f"{RUNTIME}-assets"


def read_toml(path: Path) -> dict[str, Any]:
    with path.open("rb") as stream:
        return tomllib.load(stream)


def production_edges(packages: list[dict[str, Any]], names: set[str], dev: set[str]) -> set[tuple[str, str]]:
    graph: dict[str, set[str]] = {}
    for package in packages:
        name = package["name"]
        if name not in names:
            continue
        if name in graph:
            raise ValueError(f"duplicate package {name}")
        dependencies = {dep.split()[0] for dep in package.get("dependencies", [])}
        graph[name] = dependencies & names
    if set(graph) != names:
        raise ValueError(f"missing packages {names - set(graph)}")
    tuple(TopologicalSorter(graph).static_order())
    if not dev <= graph[RUNTIME]:
        raise ValueError("missing test-only assets")
    graph[RUNTIME] -= dev
    return {(name, child) for name, children in graph.items() for child in children}


def diagram_edges(text: str, versions: dict[str, str]) -> set[tuple[str, str]]:
    diagram = text.split("```mermaid\n", 1)[1].split("```", 1)[0]
    labels: dict[str, str] = {}
    for key, name, version in re.findall(r'(\w+)\["([\w-]+) ([\d.]+)[^"]*"\]', diagram):
        if key in labels or versions.get(name) != version or name in labels.values():
            raise ValueError(f"duplicate or stale diagram node {key} {name} {version}")
        labels[key] = name
    if set(labels.values()) != versions.keys() - {ASSETS}:
        raise ValueError("unexpected or missing product node")
    edges: set[tuple[str, str]] = set()
    for line in diagram.splitlines():
        if line.strip() in {"", "flowchart TB"}:
            continue
        left, right = re.sub(r'\["[^"]*"\]', "", line).strip().split(" --> ")
        if (labels[left], labels[right]) in edges:
            raise ValueError(f"duplicate edge {line}")
        edges.add((labels[left], labels[right]))
    return edges


def rows(value: object, label: str) -> list[dict[str, object]]:
    if not isinstance(value, list):
        raise ValueError(f"expected a Cargo list: {label}")
    return [object_value(row, label) for row in value]


def resolved_packages(metadata: dict[str, object], versions: dict[str, str]) -> dict[str, str]:
    names: dict[str, str] = {}
    for package in rows(metadata.get("packages"), "packages"):
        name = package.get("name")
        if not isinstance(name, str) or name not in versions:
            continue
        identifier = package.get("id")
        if not isinstance(identifier, str) or identifier in names or name in names.values():
            raise ValueError(f"invalid or duplicate Cargo identity for {name}")
        if package.get("version") != versions[name]:
            raise ValueError(f"unexpected Cargo version for {name}")
        names[identifier] = name
    if set(names.values()) != set(versions):
        raise ValueError("Cargo metadata is missing a renderer")
    return names


def verify_resolved_edges(
    metadata: dict[str, object], versions: dict[str, str],
    production: set[tuple[str, str]], dev: set[str],
) -> None:
    # lockの依存一覧だけでは通常と開発用の兼用やbuild依存への変更を識別できない。
    names = resolved_packages(metadata, versions)
    resolve = object_value(metadata.get("resolve"), "Cargo resolve")
    seen: set[str] = set()
    kinds: set[tuple[str, str, str]] = set()
    for node in rows(resolve.get("nodes"), "nodes"):
        parent = names.get(str(node.get("id")))
        if parent is None:
            continue
        if parent in seen:
            raise ValueError(f"duplicate Cargo node: {parent}")
        seen.add(parent)
        for edge in rows(node.get("deps"), "deps"):
            child = names.get(str(edge.get("pkg")))
            if child is None:
                continue
            entries = rows(edge.get("dep_kinds"), "dep_kinds")
            if not entries:
                raise ValueError(f"missing dependency kind: {parent} -> {child}")
            for entry in entries:
                kind = entry.get("kind", "missing")
                if kind is not None and kind not in ("dev", "build"):
                    raise ValueError(f"unknown dependency kind: {kind}")
                kinds.add((parent, child, "normal" if kind is None else str(kind)))
    if seen != set(versions):
        raise ValueError("Cargo resolve is missing a renderer")
    expected = {(parent, child, "normal") for parent, child in production}
    expected.update((RUNTIME, child, "dev") for child in dev)
    if expected != kinds:
        raise ValueError(f"missing dependency kinds {expected - kinds}, unexpected {kinds - expected}")


def check() -> None:
    owners = json.loads((ROOT / "docs/release/module-proofs.json").read_text())["crates"]
    versions = {name: row["version"] for name, row in owners.items()}
    version = read_toml(ROOT / "Cargo.toml")["workspace"]["package"]["version"]
    versions.update({name: version for name in (CLI, RUNTIME, ASSETS)})
    manifest = read_toml(ROOT / "crates" / RUNTIME / "Cargo.toml")
    dev = set(manifest["dev-dependencies"]) & versions.keys()
    if dev != {ASSETS, "katana-render-drawio-assets"} or dev & manifest["dependencies"].keys():
        raise ValueError("unexpected asset dependency scope")
    packages = read_toml(ROOT / "Cargo.lock")["package"]
    expected = production_edges(packages, set(versions), dev)
    actual = diagram_edges((ROOT / "docs/render-module-dependencies.md").read_text(), versions)
    if expected != actual:
        raise ValueError(f"missing {expected - actual}, unexpected {actual - expected}")
    verify_resolved_edges(cargo_metadata(ROOT), versions, expected, dev)
    print(f"{len(actual)} production edges, 0 build edges, {len(dev)} dev edges, no cycles")


if __name__ == "__main__":
    check()
