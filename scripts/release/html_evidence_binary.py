from __future__ import annotations

from pathlib import Path
from pathlib import PurePath
from pathlib import PurePosixPath
from pathlib import PureWindowsPath
from typing import NamedTuple
from typing import TypedDict
from collections.abc import Callable
from collections.abc import Mapping
from html_evidence_types import CATALOG_SOURCE_SUFFIX
from html_evidence_values import _object, _text, digest, read_json, require


class FilePin(TypedDict):
    path: str
    sha256: str


class CatalogBinaryRefs(NamedTuple):
    proof_ref: FilePin
    build_report_ref: FilePin
    binary_ref: FilePin
    current_build_report_ref: FilePin


def _logical_absolute_path(value: object, label: str) -> tuple[str, PurePath]:
    text = _text(value, label)
    windows = PureWindowsPath(text)
    if windows.is_absolute():
        require(str(windows) == text and ".." not in windows.parts,
                label + " must be a canonical absolute path")
        return text, windows
    posix = PurePosixPath(text)
    require(posix.is_absolute() and not text.startswith("//")
            and posix.as_posix() == text and ".." not in posix.parts,
            label + " must be a canonical absolute path")
    return text, posix


def _catalog_source_target(catalog_path: str, windows: bool) -> PurePath:
    catalog: PurePath = PureWindowsPath(catalog_path) if windows else PurePosixPath(catalog_path)
    parts = catalog.parts
    expected = (tuple(part.casefold() for part in CATALOG_SOURCE_SUFFIX)
                if windows else CATALOG_SOURCE_SUFFIX)
    actual = (tuple(part.casefold() for part in parts[-len(CATALOG_SOURCE_SUFFIX):])
              if windows else parts[-len(CATALOG_SOURCE_SUFFIX):])
    require(actual == expected, "catalog path cannot identify its source repository root")
    prefix = parts[:-len(CATALOG_SOURCE_SUFFIX)]
    target = PureWindowsPath(*prefix, "target") if windows else PurePosixPath(*prefix, "target")
    return target


def validate_catalog_binary_proof(
    manifest: Mapping[str, object], read_file: Callable[[FilePin], Path],
) -> CatalogBinaryRefs:
    require(manifest.get("schema") == "krr-html84-catalog-captures-v2",
            "catalog capture manifest schema differs")
    binary_path, binary = _logical_absolute_path(
        manifest.get("binaryPath"), "catalog frozen binary path",
    )
    binary_sha = _text(manifest.get("binarySha256"), "catalog frozen binary SHA")
    digest(binary_sha)
    catalog_path, catalog = _logical_absolute_path(
        manifest.get("catalogPath"), "catalog feature catalog path",
    )
    require(isinstance(binary, PureWindowsPath) == isinstance(catalog, PureWindowsPath),
            "catalog binary and feature catalog path platforms differ")
    source_target = _catalog_source_target(catalog_path, isinstance(catalog, PureWindowsPath))
    require(not binary.is_relative_to(source_target),
            "catalog frozen binary must be canonical and outside target")
    proof_ref = _object(manifest.get("binaryProof"), "catalog binary proof reference")
    require(set(proof_ref) == {"path", "sha256"}, "catalog binary proof reference fields differ")
    proof_path, _ = _logical_absolute_path(proof_ref["path"], "catalog binary proof path")
    proof_sha = _text(proof_ref["sha256"], "catalog binary proof SHA")
    digest(proof_sha)
    normalized_proof_ref: FilePin = {"path": proof_path, "sha256": proof_sha}
    proof = read_json(read_file(normalized_proof_ref))
    require(set(proof) == {"schema", "buildReport", "buildReportSha256", "source", "path", "sha256"}
            and proof.get("schema") == "krr-html84-capture-binary-v1",
            "catalog binary proof schema/fields differ")
    report_path, _ = _logical_absolute_path(proof["buildReport"], "catalog Cargo build report path")
    report_sha = _text(proof["buildReportSha256"], "catalog Cargo build report SHA")
    _logical_absolute_path(proof["source"], "catalog Cargo selected executable")
    proven_path, _ = _logical_absolute_path(proof["path"], "catalog frozen binary proof path")
    proven_sha = _text(proof["sha256"], "catalog frozen binary proof SHA")
    digest(report_sha)
    digest(proven_sha)
    require(proven_path == binary_path and proven_sha == binary_sha,
            "catalog binary proof does not bind the manifest binary")
    report_ref: FilePin = {"path": report_path, "sha256": report_sha}
    binary_ref: FilePin = {"path": binary_path, "sha256": binary_sha}
    read_file(report_ref)
    read_file(binary_ref)
    current = _object(manifest.get("currentBuild"), "catalog current build proof")
    require(set(current) == {"path", "sha256", "source", "binarySha256"},
            "catalog current build proof fields differ")
    current_path, _ = _logical_absolute_path(current["path"], "catalog current build report path")
    current_sha = _text(current["sha256"], "catalog current build report SHA")
    _logical_absolute_path(current["source"], "catalog current selected executable")
    current_binary_sha = _text(current["binarySha256"], "catalog current binary SHA")
    digest(current_sha)
    digest(current_binary_sha)
    require(current_binary_sha == binary_sha,
            "catalog current build proof does not bind the captured binary")
    current_build_report_ref: FilePin = {"path": current_path, "sha256": current_sha}
    read_file(current_build_report_ref)
    return CatalogBinaryRefs(normalized_proof_ref, report_ref, binary_ref,
                             current_build_report_ref)
