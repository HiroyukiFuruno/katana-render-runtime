#!/usr/bin/env python3
"""Stable executable entry point for the release target guard."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, cast


def _load(name: str) -> ModuleType:
    path = Path(__file__).with_name(f"{name}.py")
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load release target helper {name}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


_load("release_target_manifest")
_core = cast(Any, _load("release_target_core"))
_cli = cast(Any, _load("release_target_cli"))

PUBLISHED_V0422_SNAPSHOT = _core.PUBLISHED_V0422_SNAPSHOT
PUBLISHED_V0422_RELEASE_MANIFEST_SHA256 = _core.PUBLISHED_V0422_RELEASE_MANIFEST_SHA256
PUBLISHED_V0426_SNAPSHOT = _core.PUBLISHED_V0426_SNAPSHOT
REQUIRED_LATEST_RELEASE = _core.REQUIRED_LATEST_RELEASE
REQUIRED_TARGET_RELEASE = _core.REQUIRED_TARGET_RELEASE
REQUIRED_RELEASE_COMMITS = _core.REQUIRED_RELEASE_COMMITS
REQUIRED_RELEASE_SOURCE_COMMITS = _core.REQUIRED_RELEASE_SOURCE_COMMITS
REQUIRED_RELEASE_CANDIDATE_ANCESTORS = _core.REQUIRED_RELEASE_CANDIDATE_ANCESTORS
REQUIRED_RELEASE_BASE = _core.REQUIRED_RELEASE_BASE
REQUIRED_RELEASE_MANIFEST_SHA256 = _core.REQUIRED_RELEASE_MANIFEST_SHA256
RELEASE_VALIDATION_SNAPSHOT = _core.RELEASE_VALIDATION_SNAPSHOT
RELEASE_GATE_PATHS = _core.RELEASE_GATE_PATHS
REQUIRED_RELEASE_MANIFEST_PATTERN = _core.REQUIRED_RELEASE_MANIFEST_PATTERN
RELEASE_VALIDATION_SNAPSHOT_PATTERN = _core.RELEASE_VALIDATION_SNAPSHOT_PATTERN
StableVersion = _core.StableVersion
parse_args = _core.parse_args
request_headers = _core.request_headers
latest_github_release = _core.latest_github_release
latest_remote_tag = _core.latest_remote_tag
resolve_head_commit = _core.resolve_head_commit
missing_required_commits = _core.missing_required_commits
release_manifest_sha256 = _core.release_manifest_sha256
release_tree_matches = _core.release_tree_matches
rewrite_required_release_manifest = _core.rewrite_required_release_manifest
update_required_release_manifest = _core.update_required_release_manifest
main = _cli.main


if __name__ == "__main__":
    raise SystemExit(main())
