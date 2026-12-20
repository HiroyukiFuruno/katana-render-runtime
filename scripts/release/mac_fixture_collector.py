from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import Mock
from unittest.mock import patch
import macos_binding_check
import macos_bun
import macos_environment
import macos_github
import macos_host
import macos_just
import macos_nextest
import macos_policy
import macos_rust_manifest
import macos_rust_proof
import macos_tool_binding
import macos_tool_versions
import macos_workflow_identity
import macos_worktree
import subprocess

from mac_fixture_api import EVIDENCE, JavaHomeRunner, TrustedExecutableSelector
from mac_fixture_bun import fixture_bun_binding
from mac_fixture_metadata import (
    BASE,
    HEAD,
    REPOSITORY,
    RUST_COMPONENT_DIGESTS,
    STABLE_RUST,
    fixture_host_tool_proof,
)
from mac_fixture_rust import fixture_rust_proof


def collector_environment(cargo_target_dir: Path) -> dict[str, str]:
    value: object = EVIDENCE.command_environment(
        cargo_target_dir,
        cargo_target_dir.parent / "evidence-cargo-home",
        cargo_target_dir.parent / "evidence-bun-cache",
    )
    if not isinstance(value, dict):
        raise AssertionError("fixture command environment must be a mapping")
    environment: dict[str, str] = {}
    for key, item in value.items():
        if not isinstance(key, str) or not isinstance(item, str):
            raise AssertionError("fixture command environment must contain text entries")
        environment[key] = item
    return environment


@contextmanager
def collector_validation_patches(
    directory: Path,
    versions: dict[str, str],
    command_result: subprocess.CompletedProcess[str],
) -> Iterator[Mock]:
    with (
        patch.object(EVIDENCE.platform, "system", return_value="Darwin"),
        patch.object(EVIDENCE.platform, "machine", return_value="arm64"),
        patch.object(macos_worktree, "git_status", return_value=""),
        patch.object(macos_worktree, "run_git", side_effect=[HEAD, BASE]),
        patch.object(macos_workflow_identity, "workflow_digest", return_value="d" * 64),
        patch.object(macos_github, "gh_token", return_value="existing-token"),
        collector_binding_patches(),
        patch.object(macos_github, "api_request", side_effect=[
            {"full_name": REPOSITORY, "owner": {"login": "owner"}}, {"login": "owner"},
            {"number": 7, "state": "open", "base": {"sha": BASE, "ref": "master", "repo": {"full_name": REPOSITORY}},
             "head": {"sha": HEAD, "repo": {"full_name": REPOSITORY}}},
        ]),
        patch.object(macos_host, "macos_product_version", return_value="27.2.1"),
        patch.object(macos_worktree, "require_standard_index_flags"),
        patch.object(macos_worktree, "head_worktree_bytes_digest", return_value="source-hash"),
        patch.object(macos_tool_versions, "tool_versions", return_value=versions),
        patch.object(macos_host, "detect_java_home", return_value="/validated/JDK21"),
        patch.object(macos_rust_manifest, "fetch_stable_manifest_versions", return_value=STABLE_RUST),
        patch.object(macos_policy, "ROOT", directory),
        patch.object(
            EVIDENCE.subprocess, "run",
            return_value=command_result,
        ) as run,
    ):
        yield run


@contextmanager
def command_binding_patches(
    account: Path,
    homebrew: Path,
    java_root: Path,
    executable_selector: TrustedExecutableSelector,
    java_home_runner: JavaHomeRunner,
) -> Iterator[None]:
    with (
        patch.object(macos_host, "account_home", return_value=account),
        patch.object(macos_policy, "HOMEBREW_ROOT", homebrew),
        patch.object(macos_policy, "JAVA_INSTALL_ROOT", java_root),
        patch.object(macos_host, "trusted_executable", side_effect=executable_selector),
        patch.object(EVIDENCE.subprocess, "run", side_effect=java_home_runner),
    ):
        yield


@contextmanager
def collector_binding_patches() -> Iterator[None]:
    fake_just = EVIDENCE.JustBinding(
        Path("/trusted-just/just"), "just 1.40.0", "1.40.0", "just-1.40.0-aarch64-apple-darwin.tar.gz",
        "https://github.com/casey/just/releases/download/1.40.0/just-1.40.0-aarch64-apple-darwin.tar.gz", "a" * 64, "b" * 64,
    )
    fake_bun = fixture_bun_binding()
    with (
        patch.object(macos_just, "download_trusted_just", return_value=fake_just),
        patch.object(macos_bun, "download_trusted_bun", return_value=fake_bun),
        patch.object(macos_nextest, "download_trusted_nextest", return_value=Path("/fixture/cargo-nextest")),
        patch.object(macos_tool_binding, "command_binding", return_value=EVIDENCE.CommandBinding(
            "/bin", {}, {}, RUST_COMPONENT_DIGESTS, fixture_host_tool_proof(),
        )),
        patch.object(macos_rust_proof, "fetch_official_rust_component_proof", return_value=fixture_rust_proof()),
        patch.object(macos_environment, "command_environment", return_value={"PATH": "/bin", "JAVA_HOME": "/java"}),
        patch.object(macos_binding_check, "assert_command_binding"),
        patch.object(macos_binding_check, "bind_command", side_effect=lambda argv, _binding: list(argv)),
    ):
        yield
