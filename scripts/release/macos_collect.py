from __future__ import annotations

from pathlib import Path
from typing import Any
import os
import platform
import shutil
import subprocess
import tempfile
import time

import macos_binding_check
import macos_github
import macos_host
import macos_policy
import macos_rust_manifest
import macos_tool_versions
import macos_workflow_identity
import macos_worktree
from macos_commands import COMMANDS, SCOPE_PARAMETERS, command_environment_for, scope_digest
from macos_github import base_is_merged, canonical_owner, utc_now, validate_pr
from macos_host import is_supported_macos
from macos_model import EvidenceError, RustComponentProof, canonical, sha256_bytes
from macos_pinned_tools import validate_pinned_tools
from macos_policy import PREPARATION_COMMANDS, SCHEMA
from macos_prepare import prepare_command_environment
from macos_publish import publish_receipt
from macos_rust_proof import validate_stable_rust_tools, verify_installed_rust_components
from macos_workflow_identity import workflow_scope_supported
from macos_worktree import clean_existing_node_modules


def collect(repository: str, number: int, publish: bool) -> int:
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        raise EvidenceError("local collection requires macOS Apple Silicon")
    if not is_supported_macos(macos_host.macos_product_version()):
        raise EvidenceError("local collection requires macOS 26 or 27, matching the hosted macOS runner")
    macos_worktree.require_standard_index_flags()
    if macos_worktree.git_status():
        raise EvidenceError("working tree must be clean before collection")
    before_head = macos_worktree.run_git("rev-parse", "HEAD")
    before_source = macos_worktree.head_worktree_bytes_digest(before_head)
    if not workflow_scope_supported():
        raise EvidenceError("current workflow contains an unsupported macOS step")
    before_workflow = macos_workflow_identity.workflow_digest()
    token = macos_github.gh_token()
    owner = canonical_owner(macos_github.api_request(token, "GET", f"repos/{repository}"), repository)
    login = macos_github.api_request(token, "GET", "user") if publish else None
    if publish and (not isinstance(login, dict) or login.get("login", "").lower() != owner.lower()):
        raise EvidenceError("publishing requires authentication as the repository owner")
    pr_path = f"repos/{repository}/pulls/{number}"
    pr_initial = macos_github.api_request(token, "GET", pr_path)
    base_sha, head_sha = validate_pr(pr_initial, repository, number)
    if head_sha != before_head:
        raise EvidenceError("local HEAD does not match the pull request head")
    if macos_worktree.run_git("merge-base", base_sha, head_sha) != base_sha:
        raise EvidenceError("local HEAD must include the exact current PR base commit")

    logs_dir = macos_policy.ROOT / "tmp/local-macos-evidence" / f"{number}-{head_sha[:12]}-{int(time.time())}"
    logs_dir.mkdir(parents=True, exist_ok=False)
    isolated_inputs_dir = Path(tempfile.mkdtemp(prefix="krr-local-macos-inputs-")).resolve()
    cargo_home = isolated_inputs_dir / "cargo-home"
    cargo_home.mkdir()
    cargo_target_dir = isolated_inputs_dir / "cargo-target"
    cargo_target_dir.mkdir()
    bun_cache_dir = isolated_inputs_dir / "bun-cache"
    bun_cache_dir.mkdir()
    logs: list[dict[str, Any]] = []
    smoke_output = str(logs_dir / "plantuml-sequence.svg")
    bootstrap_env, just_binding, bun_binding, binding, command_env = prepare_command_environment(
        token, isolated_inputs_dir, cargo_target_dir, cargo_home, bun_cache_dir,
    )

    def run_command(command_id: str, argv_template: tuple[str, ...]) -> None:
        if os.path.lexists(cargo_home / "bin/cargo-nextest"):
            raise EvidenceError("isolated Cargo home contains a shadowing cargo-nextest")
        macos_binding_check.assert_command_binding(binding, just_binding)
        argv = macos_binding_check.bind_command(
            tuple(part.format(plantuml_output=smoke_output) for part in argv_template), just_binding
        )
        start = time.monotonic()
        if command_id == "graphviz-install":
            # WHY: 任意のHomebrewを実行せず、公式bottleと導入済み実体の一致でCI準備stepを確認する。
            result = subprocess.CompletedProcess(
                argv, 0, "", "Verified Graphviz installation against the official bottles and runtime closure.\n",
            )
        else:
            result = subprocess.run(
                argv, cwd=macos_policy.ROOT, env=command_environment_for(command_id, command_env),
                text=True, capture_output=True,
            )
        macos_binding_check.assert_command_binding(binding, just_binding)
        if os.path.lexists(cargo_home / "bin/cargo-nextest"):
            raise EvidenceError("isolated Cargo home contains a shadowing cargo-nextest")
        duration = int((time.monotonic() - start) * 1000)
        output = result.stdout + result.stderr
        if command_id == "plantuml-render" and result.returncode == 0:
            svg = Path(smoke_output).read_text(encoding="utf-8")
            if "<svg" not in svg:
                result.returncode = 1
                output += "\nPlantUML smoke output did not contain SVG\n"
        log_path = logs_dir / f"{len(logs) + 1:02d}-{command_id}.log"
        log_path.write_text(output, encoding="utf-8")
        logs.append({
            "id": command_id, "argv": argv_template, "exit_code": result.returncode,
            "duration_ms": duration, "log_sha256": sha256_bytes(output.encode()),
        })
        if result.returncode != 0:
            raise EvidenceError(f"local command failed: {command_id}; log: {log_path}")

    try:
        for command_id, argv_template in COMMANDS:
            if command_id in PREPARATION_COMMANDS:
                if command_id == "bun-install":
                    # ignoredな既存依存ファイルを検査対象へ持ち越さないよう、install前に再構築する。
                    clean_existing_node_modules()
                run_command(command_id, argv_template)
        stable_versions_before = macos_rust_manifest.fetch_stable_manifest_versions()
        versions_before = macos_tool_versions.tool_versions(
            cargo_target_dir, cargo_home, bun_cache_dir, just_binding, bun_binding, binding,
        )
        validate_pinned_tools(versions_before)
        validate_stable_rust_tools(versions_before, stable_versions_before)
        for command_id, argv_template in COMMANDS:
            if command_id not in PREPARATION_COMMANDS:
                run_command(command_id, argv_template)
        verify_installed_rust_components(
            Path(binding.executables["rustc"][0]).parent.parent,
            RustComponentProof(binding.rust_files, binding.rust_components, {}),
        )
        stable_versions_after = macos_rust_manifest.fetch_stable_manifest_versions()
        versions_after = macos_tool_versions.tool_versions(
            cargo_target_dir, cargo_home, bun_cache_dir, just_binding, bun_binding, binding,
        )
        validate_pinned_tools(versions_after)
        validate_stable_rust_tools(versions_after, stable_versions_after)
        if versions_before != versions_after or stable_versions_before != stable_versions_after:
            raise EvidenceError("tool versions changed during local checks")
    finally:
        shutil.rmtree(isolated_inputs_dir)
    versions = versions_before
    completed_at = utc_now()
    aggregate = canonical(logs)
    (logs_dir / "commands.json").write_bytes(aggregate)
    logs_sha = sha256_bytes(aggregate + b"\n".join((logs_dir / f"{i:02d}-{item['id']}.log").read_bytes() for i, item in enumerate(logs, 1)))
    macos_worktree.require_standard_index_flags()
    after_head = macos_worktree.run_git("rev-parse", "HEAD")
    after_source = macos_worktree.head_worktree_bytes_digest(after_head)
    if (
        macos_worktree.git_status() or after_head != before_head or after_source != before_source
        or macos_workflow_identity.workflow_digest() != before_workflow or not workflow_scope_supported()
    ):
        raise EvidenceError("working tree bytes, HEAD, or workflow changed during collection")
    pr_final = macos_github.api_request(token, "GET", pr_path)
    if validate_pr(pr_final, repository, number) != (base_sha, head_sha):
        raise EvidenceError("pull request base or head changed during collection")
    compare = macos_github.api_request(token, "GET", f"repos/{repository}/compare/{base_sha}...{head_sha}")
    if not base_is_merged(compare, base_sha):
        raise EvidenceError("pull request base is not included in the tested head")
    payload = {
        "schema": SCHEMA, "repository": repository, "pull_request": number,
        "base_sha": base_sha, "head_sha": head_sha, "workflow_sha256": before_workflow,
        "scope_sha256": scope_digest(before_workflow), "completed_at": completed_at,
        "platform": "macos-arm64", "tools": versions, "commands": logs,
        "environment": SCOPE_PARAMETERS, "logs_sha256": logs_sha,
    }
    proof_path = logs_dir / "evidence.json"
    proof_path.write_bytes(canonical(payload))
    print(f"Local macOS checks passed. Logs and attestation: {proof_path}")
    if publish:
        return publish_receipt(token, repository, number, owner, base_sha, head_sha, before_workflow, payload)
    return 0
