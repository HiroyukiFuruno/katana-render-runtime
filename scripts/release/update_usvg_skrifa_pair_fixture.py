"""Cargoグラフの入力を生成し、解決経路と無関係な候補を区別する。"""
from __future__ import annotations

from typing import TypedDict

REGISTRY = "registry+https://github.com/rust-lang/crates.io-index"
RUNTIME_ID = "path+file:///workspace#katana-render-runtime@0.1.0"
RESVG_ID = f"{REGISTRY}#resvg@0.48.1"
USVG_ID = f"{REGISTRY}#usvg@0.48.1"
OLD_SKRIFA_ID = f"{REGISTRY}#skrifa@0.48.0"
TARGET_SKRIFA_ID = f"{REGISTRY}#skrifa@0.44.0"


class CargoDependencyKind(TypedDict):
    kind: str | None
    target: str | None


class CargoMetadataEdge(TypedDict):
    name: str
    pkg: str
    dep_kinds: list[CargoDependencyKind]


class CargoPackageDependency(TypedDict):
    name: str
    source: str | None
    req: str
    kind: str | None
    optional: bool


class CargoPackage(TypedDict):
    id: str
    name: str
    version: str
    source: str | None
    dependencies: list[CargoPackageDependency]


class CargoResolveNode(TypedDict):
    id: str
    deps: list[CargoMetadataEdge]


class CargoResolve(TypedDict):
    nodes: list[CargoResolveNode]


class CargoMetadata(TypedDict):
    packages: list[CargoPackage]
    workspace_members: list[str]
    resolve: CargoResolve


def edge(name: str, package_id: str) -> CargoMetadataEdge:
    return {
        "name": name,
        "pkg": package_id,
        "dep_kinds": [{"kind": None, "target": None}],
    }


def dependency(
    name: str, requirement: str, source: str | None, kind: str | None = None
) -> CargoPackageDependency:
    return {
        "name": name,
        "source": source,
        "req": requirement,
        "kind": kind,
        "optional": True,
    }


def metadata(
    direct_id: str = TARGET_SKRIFA_ID,
    direct_req: str = "^0.44",
    resvg_name: str = "resvg",
    usvg_name: str = "usvg",
    include_decoy: bool = False,
) -> CargoMetadata:
    resvg_id = f"{REGISTRY}#{resvg_name}@0.48.1"
    usvg_id = f"{REGISTRY}#{usvg_name}@0.48.1"
    versions = {
        OLD_SKRIFA_ID: "0.48.0",
        TARGET_SKRIFA_ID: "0.44.0",
    }
    packages: list[CargoPackage] = [
        {
            "id": RUNTIME_ID,
            "name": "katana-render-runtime",
            "version": "0.1.0",
            "source": None,
            "dependencies": [dependency("skrifa", direct_req, REGISTRY)],
        },
        {
            "id": resvg_id,
            "name": resvg_name,
            "version": "0.48.1",
            "source": REGISTRY,
            "dependencies": [],
        },
        {
            "id": usvg_id,
            "name": usvg_name,
            "version": "0.48.1",
            "source": REGISTRY,
            "dependencies": [dependency("skrifa", "^0.44", REGISTRY)],
        },
    ]
    packages.extend(
        {
            "id": package_id,
            "name": "skrifa",
            "version": version,
            "source": REGISTRY,
            "dependencies": [],
        }
        for package_id, version in versions.items()
    )
    runtime_deps: list[CargoMetadataEdge] = [
        edge("resvg", resvg_id),
        edge("skrifa", direct_id),
    ]
    nodes: list[CargoResolveNode] = [
        {"id": RUNTIME_ID, "deps": runtime_deps},
        {"id": resvg_id, "deps": [edge("usvg", usvg_id)]},
        {"id": usvg_id, "deps": [edge("skrifa", TARGET_SKRIFA_ID)]},
        {"id": OLD_SKRIFA_ID, "deps": []},
        {"id": TARGET_SKRIFA_ID, "deps": []},
    ]
    if include_decoy:
        helper_id = f"{REGISTRY}#metadata-helper@0.1.0"
        decoy_id = f"{REGISTRY}#usvg@0.49.0"
        packages.extend(
            [
                {
                    "id": helper_id,
                    "name": "metadata-helper",
                    "version": "0.1.0",
                    "source": REGISTRY,
                    "dependencies": [],
                },
                {
                    "id": decoy_id,
                    "name": "usvg",
                    "version": "0.49.0",
                    "source": REGISTRY,
                    "dependencies": [],
                },
            ]
        )
        runtime_deps.append(edge("metadata-helper", helper_id))
        nodes.extend(
            [
                {"id": helper_id, "deps": [edge("usvg", decoy_id)]},
                {"id": decoy_id, "deps": []},
            ]
        )
    return {
        "packages": packages,
        "workspace_members": [RUNTIME_ID],
        "resolve": {"nodes": nodes},
    }
