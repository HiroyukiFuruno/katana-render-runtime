"""Authenticate optional host tools from official archives, without executing them."""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from macos_archive_inventory import _archive_inventory, _Budget
from macos_bottle_paths import linked_libraries, logical_image
from macos_graphviz_install import extract_bottle, install_graphviz
from macos_formula import _formula, _name
from macos_installed_tools import verify_installed_host_tools as verify_installed_host_tools
from macos_macho import NativeImage
from macos_native_libraries import (
    _native_dependencies as _native_dependencies,
    _verify_native_closure,
    resolve_inventory_path as resolve_inventory_path,
)
from macos_official_sources import FORMULA_API, fetch_official_archive, fetch_official_json
from macos_temurin import JAVA_RELEASE_API, _java_release, install_authenticated_java
from macos_tool_model import (
    CELLAR, JAVA_ANCHOR, HostToolProof as HostToolProof, InventoryEntry as InventoryEntry,
    ProvenanceError as ProvenanceError, _canonical, _sha,
)

TOOL_PROVENANCE_POLICY = "official-native-tool-closure-v2"
HOST_TCB_POLICY = "owner-trusted-collector-python-stdlib-and-fixed-apple-os-development-tools-v1"


MAX_FORMULAS = 96


def fetch_official_host_tool_proof(
    macos_version: str, *, fetch_json: Callable[[str], Any] | None = None,
    fetch_archive: Callable[[str], bytes] | None = None, java_dir: Path | None = None,
) -> HostToolProof:
    if not isinstance(macos_version, str) or re.fullmatch(r"(?:26|27)(?:\.\d+){1,2}", macos_version) is None:
        raise ProvenanceError("native tool evidence requires a supported macOS release")
    tag = {"26": "arm64_tahoe", "27": "arm64_golden_gate"}[macos_version.split(".", 1)[0]]
    read_json = fetch_json or fetch_official_json
    read_archive = fetch_archive or fetch_official_archive
    identities: dict[str, Any] = {"graphviz": [], "java": {}, "host_tcb": HOST_TCB_POLICY}
    files: dict[str, InventoryEntry] = {}
    natives: dict[str, NativeImage] = {}
    stage = java_dir.resolve().parent / "trusted-graphviz" if java_dir is not None else None
    if stage is not None:
        stage.mkdir(mode=0o700)
    pending = ["graphviz"]
    selected: set[str] = set()
    runtime_versions: dict[str, set[str]] = {}
    budget = _Budget()
    while pending:
        name = pending.pop()
        if name in selected:
            continue
        selected.add(name)
        if len(selected) > MAX_FORMULAS:
            raise ProvenanceError("Graphviz runtime dependency closure exceeds its formula bound")
        metadata = read_json(FORMULA_API + _name(name) + ".json")
        identity, dependencies = _formula(metadata, name, tag)
        for item in metadata.get("runtime_dependencies") or []:
            revision = item.get("revision", 0)
            if type(revision) is not int or not 0 <= revision <= 100_000:
                raise ProvenanceError("Homebrew runtime dependency revision is unsupported")
            version = item["version"] + (f"_{revision}" if revision else "")
            runtime_versions.setdefault(item["full_name"], set()).add(version)
        pending.extend(dependency for dependency in dependencies if dependency not in selected)
        prefix = f"{name}/{identity['version']}"
        bottle = read_archive(identity["url"])
        inventory, native = _archive_inventory(bottle, identity["sha256"], prefix, budget)
        if stage is not None:
            extract_bottle(stage, bottle, identity["sha256"])
        inventory.setdefault("INSTALL_RECEIPT.json", InventoryEntry("installer-metadata", 0, ""))
        root = CELLAR + "/" + prefix
        for relative, entry in inventory.items():
            absolute = root + "/" + relative
            if absolute in files:
                raise ProvenanceError("official Graphviz closure has overlapping installations")
            files[absolute] = InventoryEntry(entry.kind, entry.mode, root + "/" + entry.value if entry.kind == "symlink" and entry.value != "." else root if entry.kind == "symlink" else entry.value)
        natives.update({root + "/" + relative: value for relative, value in native.items()})
        files[f"/opt/homebrew/opt/{name}"] = InventoryEntry("symlink", 0, root)
        identities["graphviz"].append(identity)
    identities["graphviz"].sort(key=lambda value: value["name"])
    selected_versions = {item["name"]: item["version"] for item in identities["graphviz"]}
    if any(versions != {selected_versions.get(name)} for name, versions in runtime_versions.items()):
        raise ProvenanceError("Homebrew runtime dependency versions do not match the official closure snapshot")
    graphviz = next(value for value in identities["graphviz"] if value["name"] == "graphviz")
    dot_path = f"{CELLAR}/graphviz/{graphviz['version']}/bin/dot"
    files["/opt/homebrew/bin/dot"] = InventoryEntry("symlink", 0, dot_path)
    logical = {path: logical_image(image) for path, image in natives.items()}
    files.update(linked_libraries(files, logical))
    _verify_native_closure(files, logical, dot_path)
    java_identity = _java_release(read_json(JAVA_RELEASE_API))
    archive = read_archive(java_identity["url"])
    # WHY: JDKのtop-level名はreleaseから決まり、任意のContents/Homeを拾う選択を避ける。
    prefix = java_identity["release"].removeprefix("jdk-")
    java_prefix = f"jdk-{prefix}"
    java_bundle, java_bundle_native = _archive_inventory(archive, java_identity["sha256"], java_prefix, budget)
    java_files: dict[str, InventoryEntry] = {}
    for relative, entry in java_bundle.items():
        if not relative.startswith("Contents/Home/"):
            continue
        if entry.kind == "symlink":
            if not entry.value.startswith("Contents/Home/"):
                raise ProvenanceError("official JDK home link escapes its runtime tree")
            entry = InventoryEntry(entry.kind, entry.mode, entry.value.removeprefix("Contents/Home/"))
        java_files[relative.removeprefix("Contents/Home/")] = entry
    java_native = {relative.removeprefix("Contents/Home/"): value for relative, value in java_bundle_native.items()
                   if relative.startswith("Contents/Home/")}
    anchored_files = {JAVA_ANCHOR + "/" + relative: InventoryEntry(entry.kind, entry.mode,
                      JAVA_ANCHOR + "/" + entry.value if entry.kind == "symlink" and entry.value != "." else JAVA_ANCHOR if entry.kind == "symlink" else entry.value)
                      for relative, entry in java_files.items()}
    anchored_native = {JAVA_ANCHOR + "/" + relative: value for relative, value in java_native.items()}
    if "lib/server/libjvm.dylib" not in java_files or "lib/modules" not in java_files:
        raise ProvenanceError("official Temurin archive does not contain the complete JNI runtime")
    _verify_native_closure(anchored_files, anchored_native, JAVA_ANCHOR + "/bin/java")
    if java_dir is not None:
        install_authenticated_java(archive, java_identity, java_dir)
    identities["java"] = java_identity
    proof = HostToolProof(files, java_files, identities, dot_path, logical != natives)
    if stage is not None:
        proof = proof._replace(staged=install_graphviz(stage, proof, natives))
    return proof


def serialized_host_tool_proof(proof: HostToolProof) -> dict[str, Any]:
    return {"policy": TOOL_PROVENANCE_POLICY, "identities": proof.identities,
            "graphviz_inventory_sha256": _sha(_canonical(proof.graphviz_files)),
            "java_inventory_sha256": _sha(_canonical(proof.java_files)), "dot_path": proof.dot_path}
