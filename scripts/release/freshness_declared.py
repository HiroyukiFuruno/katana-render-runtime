from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from freshness_policy import (
    KRR_SKRIFA_MANIFEST,
    KRR_SVG_HARFRUST_ALIAS,
)
from freshness_model import (
    Version,
    Package,
)
from freshness_matching import (
    cargo_requirement_package,
)
from freshness_metadata import (
    _load_manifest_payload,
    release_cargo_manifests,
)
from freshness_holds import (
    KRR_SKIA_TARGET,
    _verified_skia_hold,
    _verified_ast_lint_hold,
    _verified_harness_nix_retention,
    verify_current_utf8_iter_retention,
)


def rust_manifest_dependencies(root: Path, coupled_skrifa_manifest: Path | None = None,
                               metadata: dict[str, object] | None = None) -> list[Package]:
    """Return direct registry requirements updated by ``cargo upgrade``."""
    dependencies_by_version: dict[tuple[str, str, int | None, str | None, str | None, bool, bool], Package] = {}

    def dependency_tables(payload: dict[str, object]) -> list[tuple[str, object]]:
        sections = ("dependencies", "dev-dependencies", "build-dependencies")
        tables = [(section, payload.get(section)) for section in sections]
        target = payload.get("target")
        if isinstance(target, dict):
            for target_name, target_config in target.items():
                if not isinstance(target_config, dict):
                    continue
                tables.extend((f"target.{target_name}.{section}", target_config.get(section)) for section in sections)
        workspace = payload.get("workspace")
        if isinstance(workspace, dict):
            tables.append(("workspace.dependencies", workspace.get("dependencies")))
        return tables

    coupled_manifest = coupled_skrifa_manifest.resolve() if coupled_skrifa_manifest is not None else None
    for manifest in release_cargo_manifests(root):
        payload = _load_manifest_payload(root, manifest)
        for scope, dependencies in dependency_tables(payload):
            if not isinstance(dependencies, dict):
                continue
            for declared_name, declaration in dependencies.items():
                if not isinstance(declared_name, str):
                    raise ValueError(f"invalid Rust dependency name in {manifest}")
                if (manifest == root / "scripts/html/performance-harness/Cargo.toml"
                        and scope == "dependencies" and declared_name == "nix"
                        and declaration == {"version": "0.31.3", "default-features": False,
                                            "features": ["resource"]}
                        and _verified_harness_nix_retention(root)):
                    continue
                if (manifest == root / KRR_SKRIFA_MANIFEST and scope == "dependencies"
                        and declared_name == "image-webp" and declaration == "0.2.4"):
                    verify_current_utf8_iter_retention(root)
                    continue
                if (
                    coupled_manifest is not None
                    and manifest.resolve() == coupled_manifest
                    and scope == "dependencies"
                    and declared_name in {"skrifa", KRR_SVG_HARFRUST_ALIAS}
                ):
                    continue
                version: object | None = declaration
                package_name = declared_name
                if isinstance(declaration, dict):
                    if "path" in declaration or "git" in declaration or declaration.get("workspace") is True:
                        continue
                    # Cargo resolves named alternate registries through their
                    # configured index.  crates.io's API cannot establish
                    # freshness for the same package name there, so leave
                    # this requirement to the Cargo lockfile resolver below.
                    if "registry" in declaration:
                        registry = declaration.get("registry")
                        if not isinstance(registry, str) or not registry:
                            raise ValueError(f"invalid Rust dependency registry in {manifest}: {declared_name}")
                        continue
                    version = declaration.get("version")
                    package = declaration.get("package")
                    if package is not None:
                        if not isinstance(package, str):
                            raise ValueError(f"invalid Rust dependency package name in {manifest}: {declared_name}")
                        package_name = package
                if not isinstance(version, str):
                    continue
                try:
                    package = cargo_requirement_package(package_name, version)
                except ValueError as exc:
                    raise ValueError(
                        f"unsupported Cargo version requirement in {manifest}: {declared_name} = {version!r}"
                    ) from exc
                if (metadata is not None and manifest.resolve() == (root / KRR_SKRIFA_MANIFEST).resolve()
                        and scope == f"target.{KRR_SKIA_TARGET}.dependencies"
                        and declared_name == "skia-safe"
                        and declaration == {"version": "=0.156.0", "default-features": False,
                                            "features": ["binary-cache", "pdf"]}
                        and _verified_skia_hold(root, metadata)):
                    package = replace(package, skia_hold_candidate=True)
                if (metadata is not None and manifest.resolve() == (root / "Cargo.toml").resolve()
                        and scope == "workspace.dependencies" and declared_name == "katana-ast-lint"
                        and declaration == "=0.5.3" and _verified_ast_lint_hold(root, metadata)):
                    package = replace(package, ast_lint_hold_candidate=True)
                dependencies_by_version[
                    (
                        package.name, package.current, package.incompatible_prefix_length,
                        package.requirement_operator, package.cargo_requirement, package.skia_hold_candidate,
                        package.ast_lint_hold_candidate,
                    )
                ] = package
    return sorted(dependencies_by_version.values(), key=lambda package: (package.name, Version.parse(package.current)))
