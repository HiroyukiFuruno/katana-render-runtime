"""Authenticate HTML diagnostic sources against a published Cargo package."""

from __future__ import annotations

import hashlib
import json
import tarfile
from pathlib import Path, PurePosixPath


PACKAGE = "katana-render-html"
REQUIRED = (
    "Cargo.toml",
    "Cargo.lock",
    "src/lib.rs",
    "src/renderer/backends/html_interactive/tests/feature_diagnostic.rs",
    "src/renderer/backends/html_interactive/tests/toc_diagnostic.rs",
    "src/renderer/backends/html_interactive/tests/feature_diagnostic_writing_mode_geometry.rs",
    "src/renderer/backends/html_interactive/tests/chrome_interactions.rs",
    "src/markdown/chrome_font_identity_probe_tests.rs",
    "tests/fixtures/html/interaction-fidelity.html",
)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _proof(root: Path) -> tuple[str, str]:
    source = root / "docs" / "release" / "module-proofs.json"
    try:
        row = json.loads(source.read_bytes())["crates"][PACKAGE]
        version = row["version"]
        checksum = row["checksum"]
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
        raise ValueError("invalid katana-render-html module proof") from error
    if not isinstance(version, str) or not isinstance(checksum, str):
        raise ValueError("module proof version/checksum must be strings")
    if len(checksum) != 64 or any(char not in "0123456789abcdef" for char in checksum):
        raise ValueError("module proof checksum must be SHA256")
    return version, checksum


def _archive(directory: Path, version: str, expected: str) -> Path:
    index = directory.parent
    if (directory.name != f"{PACKAGE}-{version}" or index.parent.name != "src"
            or index.parent.parent.name != "registry" or directory.resolve() != directory):
        raise ValueError("invalid HTML registry source path")
    archive = index.parent.parent / "cache" / index.name / f"{directory.name}.crate"
    if not archive.is_file() or archive.resolve() != archive:
        raise ValueError("published HTML archive is missing or not regular")
    with archive.open("rb") as stream:
        checksum = hashlib.file_digest(stream, "sha256").hexdigest()
    if checksum != expected:
        raise ValueError("published HTML archive checksum differs from module proof")
    return archive


def _member_map(archive: Path, version: str) -> dict[str, bytes]:
    prefix = f"{PACKAGE}-{version}"
    result: dict[str, bytes] = {}
    seen: set[str] = set()
    with tarfile.open(archive, mode="r|*") as tar:
        for member in tar:
            name = PurePosixPath(member.name)
            if name.is_absolute() or ".." in name.parts or len(name.parts) < 2:
                raise ValueError("archive contains an unsafe member path")
            if name.parts[0] != prefix or not member.isfile():
                raise ValueError("archive contains a non-regular or foreign member")
            relative = PurePosixPath(*name.parts[1:]).as_posix()
            if relative in seen:
                raise ValueError(f"archive contains duplicate member: {relative}")
            seen.add(relative)
            if relative not in REQUIRED:
                continue
            extracted = tar.extractfile(member)
            if extracted is None:
                raise ValueError(f"archive member has no bytes: {relative}")
            result[relative] = extracted.read()
    return result


def diagnostic_sources(root: Path, directory: Path) -> dict[str, str]:
    version, checksum = _proof(root)
    archive = _archive(directory, version, checksum)
    archived = _member_map(archive, version)
    digests: dict[str, str] = {}
    for relative in REQUIRED:
        source = directory / relative
        if not source.is_file() or source.resolve() != source:
            raise ValueError(f"published HTML source is missing or not regular: {relative}")
        local = source.read_bytes()
        packaged = archived.get(relative)
        if packaged is None or packaged != local:
            raise ValueError(f"registry archive differs from source: {relative}")
        if relative == "tests/fixtures/html/interaction-fidelity.html":
            bundled = root / relative
            if bundled.is_symlink() or not bundled.is_file() or bundled.read_bytes() != local:
                raise ValueError("interaction fidelity input differs from KRR")
        digests[relative] = _sha256(local)
    return digests
