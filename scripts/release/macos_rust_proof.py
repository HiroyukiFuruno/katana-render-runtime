from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib import request
import re
import stat

from macos_model import EvidenceError, RustComponentProof, sha256_bytes
from macos_policy import RUST_HOST
from macos_rust_archive import derive_rust_component_proof, download_rust_component
from macos_rust_manifest import parse_stable_rust_components, read_release_manifest


def rustup_digest() -> str:
    # rustupはRustのコンポーネントに含まれず、独立して安定版が配布される。
    url = f"https://static.rust-lang.org/rustup/dist/{RUST_HOST}/rustup-init.sha256"
    try:
        with request.urlopen(url, timeout=15) as response:
            if response.geturl() != url:
                raise EvidenceError("unexpected Rustup checksum redirect")
            raw = response.read(257)
    except OSError as exc:
        raise EvidenceError("official Rustup checksum is unavailable") from exc
    match = re.fullmatch(rb"([0-9a-f]{64}) [ *](?:\./)?rustup-init\n?", raw)
    if not match:
        raise EvidenceError("invalid official Rustup checksum")
    return match[1].decode("ascii")


def fetch_official_rust_component_proof() -> RustComponentProof:
    manifest, _ = read_release_manifest()
    components = parse_stable_rust_components(manifest)
    archives = {component.name: download_rust_component(component) for component in components}
    proof = derive_rust_component_proof(components, archives)
    return proof._replace(executables={**proof.executables, "rustup": rustup_digest()})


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
