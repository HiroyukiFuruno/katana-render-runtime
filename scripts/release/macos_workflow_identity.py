from __future__ import annotations

from pathlib import Path

import macos_policy
from macos_model import sha256_bytes


WORKFLOW = macos_policy.ROOT / ".github/workflows/test-and-build.yml"
SUPPORTED_WORKFLOW_SHA256 = "90c725cbb7b4340db893396ec34859e5d2d3bef23d53d04de7e54a60024d9981"


def workflow_digest(path: Path = WORKFLOW) -> str:
    return sha256_bytes(path.read_bytes())


def workflow_scope_supported(path: Path = WORKFLOW) -> bool:
    """workflowが明示承認済みの内容と一致する場合だけlocal証跡を許可する。"""
    try:
        return sha256_bytes(path.read_bytes()) == SUPPORTED_WORKFLOW_SHA256
    except OSError:
        return False
