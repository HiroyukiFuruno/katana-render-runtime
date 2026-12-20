"""Manage isolation, output paths and retry checkpoints for root Nextest coverage."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import json
import os
from pathlib import Path
import sys
import uuid
import native_coverage_local_result as local
from native_nextest_coverage_commands import REPORT_DIRECTORY, clean_arguments
import native_nextest_retry_artifacts as artifacts
import native_nextest_retry_checkpoint as checkpoint


@contextmanager
def _root_lock(path: Path) -> Iterator[None]:
    hooks = str(Path(__file__).resolve().parents[1] / "hooks")
    sys.path.insert(0, hooks)
    try:
        from local_review_lock import review_lock
        from local_review_state import ReviewError
        from coverage_registry_lock import registry_read_lock
    finally:
        sys.path.remove(hooks)

    try:
        with review_lock(path), registry_read_lock():
            yield
    except ReviewError as error:
        raise ValueError(str(error)) from error


def _child_environment(repo: Path) -> dict[str, str]:
    environment = dict(os.environ)
    environment.pop("LLVM_PROFILE_FILE", None)
    environment.pop("LLVM_PROFILE_FILE_NAME", None)
    environment.update({
        "CARGO_TARGET_DIR": str(repo / "target"),
        "CARGO_LLVM_COV_TARGET_DIR": str(repo / "target/llvm-cov-target"),
        "NEXTEST_STATE_DIR": str(repo / "target/nextest-root-state"),
    })
    return environment


def _guarded(repo: Path, mode: str, cargo: list[str], arguments: list[str]) -> list[str]:
    profile = repo / "target/llvm-cov-target/krr-coverage"
    retains_profile = mode == "--coverage-collection-domain" or (
        mode == "--coverage-domain" and arguments == clean_arguments()
    )
    retain = (["--retain-profile", str(profile)]
              if retains_profile and profile.is_dir() else [])
    return [
        sys.executable, str(repo / "scripts/build/cargo_capacity_guard.py"),
        *retain, mode, "root", "--", *cargo, *arguments,
    ]


def _attempt_directory(repo: Path) -> Path:
    parent = repo / REPORT_DIRECTORY / "root-nextest-attempts"
    parent.mkdir(exist_ok=True)
    if parent.is_symlink() or parent.resolve() != parent or not parent.is_dir():
        raise ValueError("Nextest attempt parent must be a physical directory")
    directory = parent / str(uuid.uuid4())
    directory.mkdir()
    return directory


def _new_run_id(repo: Path, before: set[str]) -> str | None:
    try:
        added = artifacts.recorded_run_ids(repo) - before
    except (OSError, ValueError):
        return None
    return next(iter(added)) if len(added) == 1 else None


def _stable_checkpoint(repo: Path, identity_sha: str, run_id: str | None, code: int) -> None:
    if run_id is None or code not in {0, 100}:
        return
    try:
        _, identity, _ = local._current_run(repo, "root")
        if identity.get("cacheable") is not True or identity.get("baseIdentitySha256") != identity_sha:
            return
        created = checkpoint.write_checkpoint(repo, identity_sha, run_id, code)
        print(json.dumps({"nextestRetryCheckpoint": created, "testExit": code}), flush=True)
    except (OSError, ValueError) as error:
        print(f"Nextest checkpoint unavailable: {error}", file=sys.stderr)


def _read_retry_checkpoint(
    repo: Path, identity_sha: str, cacheable: bool
) -> dict[str, object] | None:
    if cacheable:
        cached, reason = checkpoint.inspect_checkpoint(repo, identity_sha)
    else:
        cached, reason = None, "non-cacheable"
    print(json.dumps({"nextestRetryCheckpointRead": reason}), flush=True)
    return cached
