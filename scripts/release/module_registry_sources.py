"""Verify source files against a package archive in the local Cargo registry."""

from __future__ import annotations

import hashlib
import json
import tarfile
from pathlib import Path, PurePosixPath


def _proof(root: Path, package: str) -> tuple[str, str]:
    source = root / "docs" / "release" / "module-proofs.json"
    try:
        row = json.loads(source.read_bytes())["crates"][package]
        version = row["version"]
        checksum = row["checksum"]
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
        raise ValueError(f"invalid {package} module proof") from error
    if not isinstance(version, str) or not isinstance(checksum, str):
        raise ValueError("module proof version/checksum must be strings")
    if len(checksum) != 64 or any(char not in "0123456789abcdef" for char in checksum):
        raise ValueError("module proof checksum must be SHA256")
    return version, checksum


def _archive(directory: Path, package: str, version: str, expected: str) -> Path:
    index = directory.parent
    if (
        directory.name != f"{package}-{version}"
        or index.parent.name != "src"
        or index.parent.parent.name != "registry"
        or directory.resolve() != directory
    ):
        raise ValueError("invalid registry source path")
    archive = index.parent.parent / "cache" / index.name / f"{directory.name}.crate"
    if not archive.is_file() or archive.resolve() != archive:
        raise ValueError("published archive is missing or not regular")
    with archive.open("rb") as stream:
        checksum = hashlib.file_digest(stream, "sha256").hexdigest()
    if checksum != expected:
        raise ValueError("published archive checksum differs from module proof")
    return archive


def _member_map(archive: Path, package: str, version: str, required: tuple[str, ...]) -> dict[str, bytes]:
    prefix = f"{package}-{version}"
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
            if relative not in required:
                continue
            extracted = tar.extractfile(member)
            if extracted is None:
                raise ValueError(f"archive member has no bytes: {relative}")
            result[relative] = extracted.read()
    return result


def registry_sources(
    root: Path, directory: Path, package: str, required: tuple[str, ...]
) -> dict[str, str]:
    version, checksum = _proof(root, package)
    archive = _archive(directory, package, version, checksum)
    archived = _member_map(archive, package, version, required)
    digests: dict[str, str] = {}
    for relative in required:
        source = directory / relative
        if not source.is_file() or source.resolve() != source:
            raise ValueError(f"published source is missing or not regular: {relative}")
        local = source.read_bytes()
        if archived.get(relative) != local:
            raise ValueError(f"registry archive differs from source: {relative}")
        digests[relative] = hashlib.sha256(local).hexdigest()
    return digests
