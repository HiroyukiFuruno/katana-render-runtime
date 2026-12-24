from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, NamedTuple

CELLAR = "/opt/homebrew/Cellar"
JAVA_ANCHOR = "/__official_temurin_home__"
MAX_METADATA_BYTES = 8 * 1024 * 1024
MAX_ARCHIVE_BYTES = 256 * 1024 * 1024


class ProvenanceError(Exception):
    """An unsupported tool installation must use hosted macOS CI instead."""


class InventoryEntry(NamedTuple):
    kind: str
    mode: int
    value: str


class StagedGraphviz(NamedTuple):
    base: Path
    files: dict[str, InventoryEntry]


class HostToolProof(NamedTuple):
    graphviz_files: dict[str, InventoryEntry]
    java_files: dict[str, InventoryEntry]
    identities: dict[str, Any]
    dot_path: str
    relocatable: bool = False
    staged: StagedGraphviz | None = None


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def _sha(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()
