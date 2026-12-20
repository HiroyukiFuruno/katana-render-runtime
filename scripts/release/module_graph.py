"""Compare the documented production graph with the actual resolved Cargo graph."""
import json
import re
import tomllib
from graphlib import TopologicalSorter
from pathlib import Path
from typing import Any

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
    print(f"{len(actual)} production edges, {len(dev)} dev edges, no cycles")


if __name__ == "__main__":
    check()
