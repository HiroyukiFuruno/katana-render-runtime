from __future__ import annotations

from pathlib import Path
from typing import Protocol
from typing import runtime_checkable
import importlib.util
import subprocess


MODULE_PATH = Path(__file__).with_name("local_macos_evidence.py")
SPEC = importlib.util.spec_from_file_location("local_macos_evidence", MODULE_PATH)
assert SPEC and SPEC.loader
EVIDENCE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(EVIDENCE)


@runtime_checkable
class InventoryEntry(Protocol):
    kind: str
    mode: int
    value: str


@runtime_checkable
class HostToolProof(Protocol):
    dot_path: str
    graphviz_files: dict[str, InventoryEntry]
    java_files: dict[str, InventoryEntry]
    identities: dict[str, InventoryEntry]


@runtime_checkable
class JustBinding(Protocol):
    path: Path
    version: str
    release_tag: str
    asset_name: str
    asset_url: str
    asset_sha256: str
    binary_sha256: str


class RustComponent(Protocol):
    name: str
    url: str
    xz_sha256: str


class TrustedExecutableSelector(Protocol):
    def __call__(self, path: Path, roots: tuple[Path, ...]) -> Path: ...


class JavaHomeRunner(Protocol):
    def __call__(
        self,
        arguments: tuple[str, ...],
        *,
        cwd: Path,
        env: dict[str, str],
        text: bool,
        capture_output: bool,
        check: bool,
    ) -> subprocess.CompletedProcess[str]: ...


def require_object_dict(value: object) -> dict[str, object]:
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        raise AssertionError("fixture JSON object must have string keys")
    return value


def require_string_dict(value: object) -> dict[str, str]:
    values = require_object_dict(value)
    result: dict[str, str] = {}
    for key, item in values.items():
        if not isinstance(item, str):
            raise AssertionError("fixture tool metadata must contain text values")
        result[key] = item
    return result


def comment_body(comment: dict[str, object]) -> str:
    body = comment.get("body")
    if not isinstance(body, str):
        raise AssertionError("fixture comment body must be text")
    return body
