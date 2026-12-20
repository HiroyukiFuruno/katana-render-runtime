from __future__ import annotations

import hashlib
from pathlib import Path

from freshness_loader import (
    tomllib,
)
from freshness_policy import (
    V0425_FROZEN_RUST_CURRENT,
    V0425_FROZEN_BUN_CURRENT,
    V0426_FROZEN_BUN_CURRENT,
    V0426_FROZEN_RUST_CURRENT,
    V0426_FROZEN_RUNTIME_CURRENT,
    V0424_FROZEN_BUN_CURRENT,
    V0424_FROZEN_RUST_CURRENT,
    V0424_FROZEN_RUNTIME_CURRENT,
)


def _has_exact_frozen_inputs(root: Path, expected: dict[Path, str]) -> bool:
    for relative_path, digest in expected.items():
        path = root / relative_path
        if not path.is_file() or path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            return False
    return True


def _is_verified_frozen_rust_resolution(root: Path) -> bool:
    return any(
        _has_exact_frozen_inputs(root, expected)
        for expected in (
            V0424_FROZEN_RUST_CURRENT,
            V0425_FROZEN_RUST_CURRENT,
            V0426_FROZEN_RUST_CURRENT,
        )
    )


def _is_verified_frozen_runtime_assets(root: Path) -> bool:
    return (
        _has_exact_frozen_inputs(root, V0424_FROZEN_RUST_CURRENT)
        and _has_exact_frozen_inputs(root, V0424_FROZEN_RUNTIME_CURRENT)
    ) or (
        _has_exact_frozen_inputs(root, V0426_FROZEN_RUST_CURRENT)
        and _has_exact_frozen_inputs(root, V0426_FROZEN_RUNTIME_CURRENT)
    )


def _is_verified_frozen_js_resolution(root: Path, current: tuple[bytes, ...]) -> bool:
    if tuple(hashlib.sha256(data).hexdigest() for data in current) != V0424_FROZEN_BUN_CURRENT:
        return False
    manifest = tomllib.loads((root / "Cargo.toml").read_text(encoding="utf-8"))
    workspace = manifest.get("workspace") if isinstance(manifest, dict) else None
    package = workspace.get("package") if isinstance(workspace, dict) else None
    return isinstance(package, dict) and package.get("version") == "0.4.24"


def _is_verified_v0425_bun_freeze(root: Path, current: tuple[bytes, ...]) -> bool:
    return (
        _has_exact_frozen_inputs(root, V0425_FROZEN_RUST_CURRENT)
        and tuple(hashlib.sha256(data).hexdigest() for data in current) == V0425_FROZEN_BUN_CURRENT
    )


def _is_verified_v0426_bun_freeze(root: Path, current: tuple[bytes, ...]) -> bool:
    return (
        _has_exact_frozen_inputs(root, V0426_FROZEN_RUST_CURRENT)
        and tuple(hashlib.sha256(data).hexdigest() for data in current) == V0426_FROZEN_BUN_CURRENT
    )
