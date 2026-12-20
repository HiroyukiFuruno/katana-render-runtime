from __future__ import annotations

import hashlib
from pathlib import Path

import macos_policy
from html_fidelity_policy import ACTION_PATHS

WORKFLOW = macos_policy.ROOT / ".github/workflows/test-and-build.yml"
SUPPORTED_WORKFLOW_SHA256 = "18b1a660944cd0e0186bf7e05172c4579c0aa38e54a35b3a4bfd68b73d3f8e7e"


def workflow_digest(path: Path = WORKFLOW) -> str:
    if path.parts[-3:] != (".github", "workflows", "test-and-build.yml"):
        raise ValueError("expected CI workflow path")
    root = path.parents[2]
    digest = hashlib.sha256()
    for relative in (path.relative_to(root), *ACTION_PATHS):
        source = root / relative
        if source.resolve(strict=True) != root.resolve(strict=True) / relative:
            raise ValueError(f"unexpected linked workflow source {relative}")
        digest.update(relative.as_posix().encode() + b"\0" + source.read_bytes() + b"\0")
    return digest.hexdigest()


def workflow_scope_supported(path: Path = WORKFLOW) -> bool:
    """呼出元と全ローカルactionが承認済みのものと一致する場合だけ証跡を再利用する。"""
    try:
        return workflow_digest(path) == SUPPORTED_WORKFLOW_SHA256
    except (OSError, ValueError):
        return False
