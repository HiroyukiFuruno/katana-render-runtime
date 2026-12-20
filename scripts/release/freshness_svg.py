from __future__ import annotations

import json
import re
from pathlib import Path

from freshness_policy import (
    KRR_SKRIFA_MANIFEST,
    KRR_SVG_ENGINE_ROOT,
    KRR_SVG_ENGINE_PROVENANCE,
    KRR_SVG_ENGINE_COMMIT,
    KRR_SVG_ENGINE_SOURCE_FILE_COUNT,
    KRR_SVG_HARFRUST_ALIAS,
    KRR_SVG_HARFRUST_PACKAGE,
)
from freshness_model import (
    Version,
)
from freshness_requirements import (
    _embedded_harfrust_requirement,
)
from freshness_metadata import (
    _runtime_metadata,
    _load_manifest_payload,
)


def verified_krr_usvg_skrifa_manifest(root: Path, metadata: dict[str, object]) -> Path | None:
    """Return KRR's embedded SVG-engine manifest after strict provenance validation."""
    manifest = root / KRR_SKRIFA_MANIFEST
    if not manifest.is_file():
        return None
    runtime_deps = _load_manifest_payload(root, manifest).get("dependencies")
    if isinstance(runtime_deps, dict) and "katana-svg-engine" in runtime_deps:
        from module_svg_provenance import verify_split_svg

        verify_split_svg(root, metadata)
        return None
    provenance_path = root / KRR_SVG_ENGINE_PROVENANCE
    engine_root = root / KRR_SVG_ENGINE_ROOT
    if not provenance_path.is_file() or not engine_root.is_dir():
        raise ValueError("KRR embedded SVG engine source or provenance is missing")
    try:
        provenance = json.loads(provenance_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(f"KRR embedded SVG engine provenance is invalid: {error}") from error
    if not isinstance(provenance, dict):
        raise ValueError("KRR embedded SVG engine provenance must be an object")
    if provenance.get("schema") != "krr-svg-engine-source-provenance-v1":
        raise ValueError("KRR embedded SVG engine provenance has an unexpected schema")
    if provenance.get("sourceCommit") != KRR_SVG_ENGINE_COMMIT:
        raise ValueError("KRR embedded SVG engine provenance has an unexpected source commit")
    if provenance.get("licenseExpression") != "Apache-2.0 OR MIT":
        raise ValueError("KRR embedded SVG engine provenance has an unexpected license")
    if provenance.get("sourceFileCount") != KRR_SVG_ENGINE_SOURCE_FILE_COUNT:
        raise ValueError("KRR embedded SVG engine provenance has an unexpected source file count")
    for relative_path in ("usvg/lib.rs", "resvg/lib.rs"):
        source_path = engine_root / relative_path
        if not source_path.is_file() or not source_path.read_bytes().strip():
            raise ValueError(f"KRR embedded SVG engine source is missing or empty: {source_path}")

    runtime, runtime_node = _runtime_metadata(metadata)
    metadata_manifest = runtime.get("manifest_path")
    if not isinstance(metadata_manifest, str) or Path(metadata_manifest).resolve() != manifest.resolve():
        raise ValueError("resolved KRR package does not match the expected runtime manifest")
    manifest_payload = _load_manifest_payload(root, manifest)
    dependencies = manifest_payload.get("dependencies")
    if not isinstance(dependencies, dict) or any(name in dependencies for name in ("resvg", "usvg")):
        raise ValueError("KRR manifest retains an external resvg/usvg dependency")
    alias_declaration = dependencies.get(KRR_SVG_HARFRUST_ALIAS)
    if not isinstance(alias_declaration, dict) or alias_declaration.get("package") != KRR_SVG_HARFRUST_PACKAGE:
        raise ValueError("KRR SVG HarfRust alias does not target the approved package")
    alias_requirement = _embedded_harfrust_requirement(alias_declaration.get("version"))
    if alias_requirement is None:
        raise ValueError("KRR SVG HarfRust alias requirement is not compatible with the embedded 0.12 API")

    runtime_dependencies = runtime.get("dependencies")
    runtime_edges = runtime_node.get("deps")
    if not isinstance(runtime_dependencies, list) or not isinstance(runtime_edges, list):
        raise ValueError("KRR runtime metadata is missing dependency edges")
    direct_harfrust = [
        dependency
        for dependency in runtime_dependencies
        if isinstance(dependency, dict)
        and dependency.get("name") == KRR_SVG_HARFRUST_PACKAGE
        and dependency.get("rename") == KRR_SVG_HARFRUST_ALIAS
        and dependency.get("kind") is None
    ]
    if len(direct_harfrust) != 1:
        raise ValueError("expected one direct normal SVG HarfRust alias in KRR")
    metadata_alias_requirement = _embedded_harfrust_requirement(direct_harfrust[0].get("req"))
    if metadata_alias_requirement is None:
        raise ValueError("KRR SVG HarfRust alias requirement is not compatible with the embedded 0.12 API")
    if metadata_alias_requirement != alias_requirement:
        raise ValueError("KRR SVG HarfRust alias requirement does not match its manifest")
    resolved_harfrust = [
        dependency
        for dependency in runtime_edges
        if isinstance(dependency, dict)
        and dependency.get("name") == KRR_SVG_HARFRUST_ALIAS
    ]
    if len(resolved_harfrust) != 1:
        raise ValueError("expected one resolved KRR SVG HarfRust alias")
    direct_skrifa = [
        dependency
        for dependency in runtime_dependencies
        if isinstance(dependency, dict) and dependency.get("name") == "skrifa" and dependency.get("kind") is None
    ]
    if len(direct_skrifa) != 1:
        raise ValueError("expected one direct normal skrifa dependency in KRR")
    requirement = direct_skrifa[0].get("req")
    if not isinstance(requirement, str) or not re.fullmatch(r"\^?0\.50(?:\.\d+)?", requirement.strip()):
        raise ValueError("KRR direct skrifa requirement is not compatible with the embedded 0.50 API")
    resolved_skrifa = [
        dependency
        for dependency in runtime_edges
        if isinstance(dependency, dict) and dependency.get("name") == "skrifa"
    ]
    if len(resolved_skrifa) != 1:
        raise ValueError("expected one resolved KRR skrifa dependency")
    packages = metadata.get("packages")
    if not isinstance(packages, list):
        raise ValueError("cargo metadata is missing packages")
    harfrust_package_id = resolved_harfrust[0].get("pkg")
    resolved_harfrust_package = next(
        (package for package in packages if isinstance(package, dict) and package.get("id") == harfrust_package_id),
        None,
    )
    if (
        not isinstance(resolved_harfrust_package, dict)
        or resolved_harfrust_package.get("name") != KRR_SVG_HARFRUST_PACKAGE
        or not isinstance(resolved_harfrust_package.get("source"), str)
        or not resolved_harfrust_package["source"].startswith("registry+")
    ):
        raise ValueError("resolved KRR SVG HarfRust alias is not the approved registry package")
    if direct_harfrust[0].get("source") != resolved_harfrust_package["source"]:
        raise ValueError("KRR SVG HarfRust alias source does not match registry resolution")
    try:
        resolved_harfrust_version = Version.parse(str(resolved_harfrust_package.get("version", "")))
    except ValueError:
        resolved_harfrust_version = None
    if (
        resolved_harfrust_version is None
        or not resolved_harfrust_version.stable
        or resolved_harfrust_version.parts[:2] != (0, 12)
        or resolved_harfrust_version.parts < alias_requirement
    ):
        raise ValueError("resolved KRR SVG HarfRust alias is not compatible with the embedded 0.12 API")
    package_id = resolved_skrifa[0].get("pkg")
    resolved_package = next((package for package in packages if isinstance(package, dict) and package.get("id") == package_id), None)
    if not isinstance(resolved_package, dict) or not isinstance(resolved_package.get("source"), str) or not resolved_package["source"].startswith("registry+"):
        raise ValueError("resolved KRR skrifa dependency is not a registry package")
    declared_source = direct_skrifa[0].get("source")
    if declared_source != resolved_package["source"]:
        raise ValueError("KRR direct skrifa dependency source does not match registry resolution")
    if not re.fullmatch(r"0\.50(?:\.\d+)?", str(resolved_package.get("version", ""))):
        raise ValueError("resolved KRR skrifa dependency is not compatible with the embedded 0.50 API")
    return manifest.resolve()
