from __future__ import annotations

import gzip
import io
import struct
import tarfile
from pathlib import PurePosixPath

from macos_macho import NativeImage, parse_image
from macos_tool_model import MAX_ARCHIVE_BYTES, MAX_METADATA_BYTES, InventoryEntry, ProvenanceError, _sha

MAX_TOTAL_ARCHIVE_BYTES = 2 * 1024 * 1024 * 1024
MAX_FILE_BYTES = 512 * 1024 * 1024
MAX_CONTENT_BYTES = 4 * 1024 * 1024 * 1024
MAX_ENTRIES = 200_000
MAX_UNCOMPRESSED_ARCHIVE_BYTES = 1024 * 1024 * 1024


class _Budget:
    def __init__(self) -> None:
        self.archives = 0
        self.content = 0
        self.entries = 0


def _safe_path(value: str) -> PurePosixPath:
    path = PurePosixPath(value)
    if (not value or "\x00" in value or "\\" in value or path.is_absolute()
            or any(part in {".", ".."} for part in value.split("/"))
            or any(not part for part in value.rstrip("/").split("/"))):
        raise ProvenanceError("official archive contains an unsafe path")
    return path


def _link_target(source: str, target: str, boundary: str) -> str:
    if not target or "\x00" in target or "\\" in target or target.startswith("/"):
        raise ProvenanceError("official archive contains an unsafe link")
    parts = list(PurePosixPath(source).parent.parts)
    for part in target.split("/"):
        if part in {"", "."}:
            continue
        if part == "..":
            if not parts:
                raise ProvenanceError("official archive link escapes its installation")
            parts.pop()
        else:
            parts.append(part)
    normalized = PurePosixPath(*parts).as_posix()
    if normalized != boundary and not normalized.startswith(boundary + "/"):
        raise ProvenanceError("official archive link escapes its installation")
    return normalized


def _archive_inventory(
    archive: bytes, digest: str, prefix: str, budget: _Budget,
) -> tuple[dict[str, InventoryEntry], dict[str, NativeImage]]:
    if not isinstance(archive, bytes) or not archive or len(archive) > MAX_ARCHIVE_BYTES or _sha(archive) != digest:
        raise ProvenanceError("official archive does not match its independent digest")
    budget.archives += len(archive)
    if budget.archives > MAX_TOTAL_ARCHIVE_BYTES:
        raise ProvenanceError("official tool closure exceeds its archive budget")
    entries: dict[str, InventoryEntry] = {}
    natives: dict[str, NativeImage] = {}
    seen: set[str] = set()
    class BoundedGzip(io.RawIOBase):
        def __init__(self) -> None:
            super().__init__()
            self.source = gzip.GzipFile(fileobj=io.BytesIO(archive))
            self.consumed = 0

        def readable(self) -> bool:
            return True

        def read(self, size: int = -1) -> bytes:
            if not 0 <= size <= MAX_FILE_BYTES:
                raise ProvenanceError("official archive requests an unsupported read size")
            content = self.source.read(min(size, MAX_UNCOMPRESSED_ARCHIVE_BYTES - self.consumed + 1))
            self.consumed += len(content)
            if self.consumed > MAX_UNCOMPRESSED_ARCHIVE_BYTES:
                raise ProvenanceError("official archive exceeds its decompressed byte bound")
            return content

    reader = BoundedGzip()
    try:
        with tarfile.open(fileobj=reader, mode="r|") as source:
            for member in source:
                budget.entries += 1
                if budget.entries > MAX_ENTRIES:
                    raise ProvenanceError("official tool closure exceeds its entry budget")
                path = _safe_path(member.name).as_posix()
                if path in seen:
                    raise ProvenanceError("official archive contains duplicate paths")
                seen.add(path)
                if member.size < 0 or member.size > MAX_FILE_BYTES:
                    raise ProvenanceError("official archive file has unsupported mode or size")
                if member.isdir():
                    # WHY: 公式JDKのsetgid directoryはgroup継承属性であり、ファイルの特殊実行権限ではない。
                    if member.mode & 0o5000:
                        raise ProvenanceError("official archive directory has privileged mode")
                    continue
                if member.mode & 0o7000:
                    raise ProvenanceError("official archive file has privileged mode")
                if not path.startswith(prefix + "/"):
                    raise ProvenanceError("official archive file is outside its expected installation")
                relative = path.removeprefix(prefix + "/")
                if relative == "INSTALL_RECEIPT.json" and not member.isfile():
                    raise ProvenanceError("installer metadata is not a regular nonexecuting file")
                if member.issym():
                    target = _link_target(path, member.linkname, prefix)
                    entries[relative] = InventoryEntry("symlink", 0, target.removeprefix(prefix + "/") if target != prefix else ".")
                elif member.isfile():
                    budget.content += member.size
                    if budget.content > MAX_CONTENT_BYTES:
                        raise ProvenanceError("official tool closure exceeds its content budget")
                    stream = source.extractfile(member)
                    if stream is None:
                        raise ProvenanceError("official archive file cannot be read")
                    content = stream.read(member.size + 1)
                    if len(content) != member.size:
                        raise ProvenanceError("official archive file length is inconsistent")
                    if relative == "INSTALL_RECEIPT.json":
                        # WHY: pour後に変わるreceiptは実行されず、真正性の根拠にも使用しない。
                        if member.mode & 0o111 or member.size > MAX_METADATA_BYTES:
                            raise ProvenanceError("installer metadata has an executable mode or excessive size")
                        entries[relative] = InventoryEntry("installer-metadata", 0, "")
                    else:
                        entries[relative] = InventoryEntry("file", member.mode & 0o111, _sha(content))
                    native = parse_image(content)
                    if native is not None:
                        natives[relative] = native
                else:
                    raise ProvenanceError("official archive contains unsupported special or hard-linked entries")
    except (tarfile.TarError, OSError, EOFError, ValueError, struct.error) as exc:
        raise ProvenanceError("official archive could not be safely parsed") from exc
    finally:
        reader.source.close()
    if not entries:
        raise ProvenanceError("official archive inventory is empty")
    return entries, natives
