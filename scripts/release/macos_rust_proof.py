from __future__ import annotations

from pathlib import Path
from typing import Any
import stat

from macos_model import EvidenceError, RustComponentProof, sha256_bytes
from macos_rust_archive import derive_rust_component_proof, download_rust_component
from macos_rust_manifest import parse_stable_rust_components, read_release_manifest


def fetch_official_rust_component_proof() -> RustComponentProof:
    manifest, _ = read_release_manifest()
    components = parse_stable_rust_components(manifest)
    archives = {component.name: download_rust_component(component) for component in components}
    return derive_rust_component_proof(components, archives)


def verify_installed_rust_components(rust_root: Path, proof: RustComponentProof) -> None:
    for relative, (executable_bits, expected_sha256) in proof.files.items():
        path = rust_root / relative
        try:
            metadata = path.lstat()
            if (not stat.S_ISREG(metadata.st_mode) or metadata.st_mode & 0o111 != executable_bits
                    or sha256_bytes(path.read_bytes()) != expected_sha256):
                raise EvidenceError("installed Rust component differs from official archive bytes")
        except OSError as exc:
            raise EvidenceError("installed Rust component file is unavailable") from exc


def validate_stable_rust_tools(tools: Any, stable_versions: Any) -> None:
    if not isinstance(tools, dict) or not isinstance(stable_versions, dict):
        raise EvidenceError("Rust toolchain evidence is invalid")
    for package, version_key in (
        ("rustc", "rustc"), ("cargo", "cargo_cli"),
        ("clippy", "clippy_cli"), ("rustfmt", "rustfmt_cli"),
    ):
        expected = stable_versions.get(version_key)
        actual = tools.get(package)
        if not isinstance(expected, str) or not isinstance(actual, str) or actual != f"{package} {expected}":
            raise EvidenceError(f"local {package} does not match the current official stable channel")
