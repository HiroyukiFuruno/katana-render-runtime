from __future__ import annotations

from pathlib import Path
from typing import Any
from typing import NamedTuple
import hashlib
import json
import local_macos_tool_provenance as TOOL_PROVENANCE
import re

from macos_policy import COMMAND_PATH_POLICY


class JustBinding(NamedTuple):
    path: Path
    version: str
    release_tag: str
    asset_name: str
    asset_url: str
    asset_sha256: str
    binary_sha256: str


class BunBinding(NamedTuple):
    release_tag: str
    asset_name: str
    asset_url: str
    asset_sha256: str
    binary_sha256: str


class CommandBinding(NamedTuple):
    path: str
    executables: dict[str, tuple[str, str]]
    rust_files: dict[str, tuple[int, str]]
    rust_components: dict[str, str]
    host_tool_proof: TOOL_PROVENANCE.HostToolProof

    def proof_value(self) -> str:
        return canonical({
            "path": self.path, "path_policy": COMMAND_PATH_POLICY,
            "executables": self.executables,
            "rust_components": self.rust_components,
            "host_tool_provenance": TOOL_PROVENANCE.serialized_host_tool_proof(self.host_tool_proof),
        }).decode("utf-8")


class RustComponent(NamedTuple):
    name: str
    url: str
    xz_sha256: str


class RustComponentProof(NamedTuple):
    files: dict[str, tuple[int, str]]
    components: dict[str, str]
    executables: dict[str, str]


class EvidenceError(Exception):
    pass


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def is_sha256(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None
