"""Prepare local coverage inputs and inspect them without modifying receipts."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys

import native_coverage_local_anchor as local_anchor
import native_coverage_local_result as local_result


def prepare_cargo_inputs(repo: Path) -> None:
    # オフラインで依存を照合するのはmacOSのローカル計測だけ。
    if sys.platform != "darwin":
        return
    if repo != Path(__file__).resolve().parents[2]:
        raise local_result.LocalCoverageError("coverage preparation requires this physical KRR repository")
    completed = subprocess.run(["just", "native-coverage-cargo-inputs"], cwd=repo, stdout=sys.stderr, check=False)
    if completed.returncode != 0:
        raise local_result.LocalCoverageError("locked Cargo dependencies unavailable before local coverage")


def local_diagnose(repo: Path, producer: str) -> dict[str, object]:
    context = local_result._local_context(repo)
    directory = local_anchor._anchor_directory(repo, create=False)
    anchor = local_anchor._read(directory, producer) if directory is not None else None
    return {
        "schema": "krr-native-local-coverage-diagnosis-v1",
        "producer": producer,
        "contextCacheable": context["cacheable"],
        "missReasons": context["missReasons"],
        "gitEnvironmentNames": sorted(name for name in os.environ if name.startswith("GIT_")),
        "gitDirectoryAvailable": local_anchor._git_directory(repo) is not None,
        "anchorDirectoryAvailable": directory is not None,
        "anchorReadable": anchor is not None,
    }
