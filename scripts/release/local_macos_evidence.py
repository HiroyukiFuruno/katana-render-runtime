#!/usr/bin/env python3
"""Collect and optionally publish owner-asserted local macOS CI evidence."""

from __future__ import annotations

from pathlib import Path
from urllib import error as error
from urllib import request as request
import argparse
import local_macos_tool_provenance
import os as os
import platform as platform
import subprocess as subprocess
import sys as sys

import macos_host
import macos_policy
import macos_workflow_identity
import macos_worktree
from macos_binding_check import (
    assert_command_binding as assert_command_binding,
    assert_trusted_just as assert_trusted_just,
    bind_command as bind_command,
)
from macos_bun import (
    assert_official_bun_binary as assert_official_bun_binary,
    materialize_trusted_bun as materialize_trusted_bun,
)
from macos_collect import collect as collect
from macos_commands import (
    COMMANDS as COMMANDS,
    LINT_CHILD_ENVIRONMENT_POLICY as LINT_CHILD_ENVIRONMENT_POLICY,
    MAC_WORKFLOW_STEP_COMMANDS as MAC_WORKFLOW_STEP_COMMANDS,
    SCOPE_PARAMETERS as SCOPE_PARAMETERS,
    command_environment_for as command_environment_for,
    scope_digest as scope_digest,
)
from macos_comments import is_expired_receipt as is_expired_receipt, reject_duplicate_keys as reject_duplicate_keys
from macos_environment import command_environment as command_environment
from macos_github import (
    api_request as api_request,
    base_is_merged as base_is_merged,
    canonical_owner as canonical_owner,
    gh_token as gh_token,
    iso_timestamp as iso_timestamp,
    publish_attestation_comment as publish_attestation_comment,
    read_comments_api as read_comments_api,
    utc_now as utc_now,
    validate_pr as validate_pr,
)
from macos_host import (
    detect_java_home as detect_java_home,
    java_home_from_settings as java_home_from_settings,
    macos_major as macos_major,
    macos_product_version as macos_product_version,
    macos_proof_matches_host as macos_proof_matches_host,
    trusted_executable as trusted_executable,
)
from macos_just import (
    download_trusted_just as download_trusted_just,
    materialize_trusted_just as materialize_trusted_just,
)
from macos_model import (
    BunBinding as BunBinding,
    CommandBinding as CommandBinding,
    EvidenceError as EvidenceError,
    JustBinding as JustBinding,
    RustComponent as RustComponent,
    RustComponentProof as RustComponentProof,
    canonical as canonical,
    is_sha256 as is_sha256,
    sha256_bytes as sha256_bytes,
)
from macos_pinned_tools import validate_pinned_tools as validate_pinned_tools
from macos_policy import (
    BUN_ASSET_NAME as BUN_ASSET_NAME,
    BUN_RELEASE_REPOSITORY as BUN_RELEASE_REPOSITORY,
    BUN_RELEASE_TAG as BUN_RELEASE_TAG,
    COMMAND_PATH_POLICY as COMMAND_PATH_POLICY,
    FRESHNESS_SECONDS as FRESHNESS_SECONDS,
    JUST_RELEASE_REPOSITORY as JUST_RELEASE_REPOSITORY,
    MARKER as MARKER,
    NEXTEST_BINARY_SHA256 as NEXTEST_BINARY_SHA256,
    PREPARATION_COMMANDS as PREPARATION_COMMANDS,
    ROOT as ROOT,
    RUST_COMPONENT_ARCHIVE_DIRS as RUST_COMPONENT_ARCHIVE_DIRS,
    RUST_COMPONENT_ARCHIVE_NAMES as RUST_COMPONENT_ARCHIVE_NAMES,
    RUST_COMPONENT_PACKAGES as RUST_COMPONENT_PACKAGES,
    RUST_EXECUTABLE_PATHS as RUST_EXECUTABLE_PATHS,
    RUST_HOST as RUST_HOST,
    RUST_RELEASE_MANIFEST_URL as RUST_RELEASE_MANIFEST_URL,
    SCHEMA as SCHEMA,
    SHA_RE as SHA_RE,
    SUPPORTED_RUST_RELEASE as SUPPORTED_RUST_RELEASE,
    SYSTEM_COMMAND_PATH as SYSTEM_COMMAND_PATH,
)
from macos_prepare import prepare_command_environment as prepare_command_environment
from macos_rust_archive import derive_rust_component_proof as derive_rust_component_proof
from macos_rust_manifest import (
    parse_stable_manifest_versions as parse_stable_manifest_versions,
    parse_stable_rust_components as parse_stable_rust_components,
    read_release_manifest as read_release_manifest,
)
from macos_rust_proof import (
    validate_stable_rust_tools as validate_stable_rust_tools,
    verify_installed_rust_components as verify_installed_rust_components,
)
from macos_tool_binding import command_binding as command_binding
from macos_tool_versions import cargo_component_versions as cargo_component_versions
from macos_verify import verify_from_api as verify_from_api
from macos_workflow_identity import (
    SUPPORTED_WORKFLOW_SHA256 as SUPPORTED_WORKFLOW_SHA256,
    WORKFLOW as WORKFLOW,
    workflow_digest as workflow_digest,
    workflow_scope_supported as workflow_scope_supported,
)
from macos_worktree import (
    clean_existing_node_modules as clean_existing_node_modules,
    git_status as git_status,
    head_worktree_bytes_digest as head_worktree_bytes_digest,
    require_standard_index_flags as require_standard_index_flags,
    run_git as run_git,
)


TOOL_PROVENANCE = local_macos_tool_provenance


def output_reuse(value: bool, output_path: str | None) -> None:
    line = f"reuse={'true' if value else 'false'}\n"
    if output_path:
        with open(output_path, "a", encoding="utf-8") as output:
            output.write(line)
    else:
        print(line, end="")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before-allocation", action="store_true", help="verify on Linux before selecting a runner")
    parser.add_argument("--verify", action="store_true", help="set reuse output from current PR proof")
    parser.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", ""))
    parser.add_argument("--pr", type=int, default=int(os.environ.get("PR_NUMBER", "0") or 0))
    parser.add_argument("--base", default=os.environ.get("PR_BASE_SHA", ""))
    parser.add_argument("--head", default=os.environ.get("PR_HEAD_SHA", ""))
    parser.add_argument("--workflow", default=str(WORKFLOW))
    parser.add_argument("--output", default=os.environ.get("GITHUB_OUTPUT"))
    parser.add_argument("--publish", action="store_true", help="publish proof using existing gh auth")
    args = parser.parse_args()
    if args.verify:
        output_reuse(False, args.output)
        try:
            workflow_path = Path(args.workflow)
            if not workflow_path.is_absolute():
                workflow_path = macos_policy.ROOT / workflow_path
            valid = bool(
                args.repo and args.pr > 0 and SHA_RE.fullmatch(args.base) and SHA_RE.fullmatch(args.head)
                and verify_from_api(
                    args.repo, args.pr, expected_base=args.base, expected_head=args.head,
                    expected_workflow_digest=macos_workflow_identity.workflow_digest(workflow_path),
                    runner_macos_version=None if args.before_allocation else macos_host.macos_product_version(),
                )
            )
            if valid and args.output:
                with open(args.output, "a", encoding="utf-8") as output:
                    output.write("reuse=true\n")
            elif valid:
                print("reuse=true")
        except Exception:
            pass
        return 0
    try:
        repository = args.repo
        if not repository:
            repository = macos_worktree.run_git("remote", "get-url", "origin").rstrip("/").removesuffix(".git").rsplit(":", 1)[-1]
        collect(repository, args.pr, args.publish)
        return 0
    except (EvidenceError, OSError, subprocess.CalledProcessError, ValueError) as exc:
        print(f"local macOS evidence: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
