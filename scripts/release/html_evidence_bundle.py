from __future__ import annotations

from pathlib import Path
import html_performance_reference as reference_domain
from html_evidence_binary import _logical_absolute_path
from html_evidence_types import FileReader, JsonObject
from html_evidence_values import _object, _objects, _text, digest, read_json, require, sha256


class Bundle:
    # 絶対パスを含む元証跡は書き換えず、輸送索引だけでファイルを再配置する。
    def __init__(self, directory: Path) -> None:
        self.directory = directory.resolve()
        self.manifest = read_json(self.directory / "bundle.json")
        require(self.manifest["schema"] == "krr-html-performance-release-bundle-v1", "unsupported transport schema")
        self.files: dict[str, tuple[Path, str]] = {}
        self.relative_files: dict[str, tuple[Path, str, str]] = {}
        used = set()
        for row in _objects(self.manifest["files"], "transport files"):
            original = _text(row["originalPath"], "original path")
            relative = Path(_text(row["relativePath"], "transport path"))
            path = (self.directory / relative).resolve()
            try:
                _logical_absolute_path(original, "original path")
            except ValueError as error:
                raise ValueError("duplicate/nonabsolute original path") from error
            require(original not in self.files, "duplicate/nonabsolute original path")
            require(not relative.is_absolute() and path.is_relative_to(self.directory) and path not in used, "invalid transport path")
            checksum = _text(row["sha256"], "transport SHA256")
            digest(checksum)
            require(path.is_file() and sha256(path) == checksum, "transport file hash mismatch")
            self.files[original] = (path, checksum)
            self.relative_files[relative.as_posix()] = (path, checksum, original)
            used.add(path)

    def file(self, reference: object) -> Path:
        ref = _object(reference, "file reference")
        digest(ref["sha256"])
        path, recorded = self.files[_text(ref["path"], "file reference path")]
        require(recorded == ref["sha256"] and sha256(path) == recorded, "original pin mismatch")
        return path

    def json(self, ref: object) -> JsonObject:
        return read_json(self.file(ref))

    def relative_reference(self, relative_path: str, checksum: str) -> JsonObject:
        digest(checksum)
        row = self.relative_files.get(relative_path)
        if row is None:
            raise ValueError("bundle-relative file pin mismatch")
        require(row[1] == checksum and sha256(row[0]) == checksum,
                "bundle-relative file pin mismatch")
        return {"path": row[2], "sha256": checksum}


class HistoricalBuildReader:
    """Resolve only references declared by the pinned historical bundle."""
    def __init__(self, reader: FileReader, manifest_ref: object, selection: reference_domain.ActiveReference) -> None:
        self.reader = reader
        manifest_path = reader.file(manifest_ref)
        require(sha256(manifest_path) == selection.bundle_manifest_sha256,
                "historical manifest pin differs")
        manifest = read_json(manifest_path)
        require(manifest.get("schema") == "krr-html-performance-release-bundle-v1"
                and manifest.get("head") == selection.source_head,
                "historical manifest identity differs")
        self.records: dict[str, str] = {}
        self.used: dict[str, str] = {}
        relative_paths: set[str] = set()
        for row in _objects(manifest.get("files"), "historical manifest files"):
            path = _text(row.get("originalPath"), "historical original path")
            _logical_absolute_path(path, "historical original path")
            relative = Path(_text(row.get("relativePath"), "historical transport path"))
            require(not relative.is_absolute() and ".." not in relative.parts
                    and relative.as_posix() not in relative_paths,
                    "historical transport path differs")
            relative_paths.add(relative.as_posix())
            checksum = _text(row.get("sha256"), "historical original SHA")
            digest(checksum)
            require(path not in self.records, "historical original path is duplicated")
            self.records[path] = checksum

    def file(self, reference: object) -> Path:
        pin = _object(reference, "historical file reference")
        path = _text(pin.get("path"), "historical file path")
        checksum = _text(pin.get("sha256"), "historical file SHA")
        require(self.records.get(path) == checksum, "historical file is not in the original bundle")
        physical = self.reader.file(pin)
        self.used[path] = checksum
        return physical

    def json(self, reference: object) -> JsonObject:
        return read_json(self.file(reference))
