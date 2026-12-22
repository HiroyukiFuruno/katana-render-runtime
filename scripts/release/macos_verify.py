from __future__ import annotations

from collections.abc import Callable
from typing import Any
import os
import time

import macos_github
import macos_host
import macos_rust_manifest
import macos_rust_proof
import macos_workflow_identity
from macos_bun import download_bun_asset, materialize_trusted_bun, validate_bun_release_metadata
from macos_commands import scope_digest
from macos_comments import accepted_comment, is_expired_receipt, parse_comment
from macos_github import base_is_merged, canonical_owner, validate_pr
from macos_host import is_supported_macos, macos_proof_matches_host
from macos_just import validate_just_release_metadata
from macos_model import EvidenceError, canonical
from macos_pinned_tools import validate_pinned_tools
from macos_policy import BUN_RELEASE_REPOSITORY, BUN_RELEASE_TAG, JUST_RELEASE_REPOSITORY
from macos_workflow_identity import workflow_scope_supported


def verify_from_api(
    repository: str, number: int, *, expected_base: str | None = None, expected_head: str | None = None,
    fetch: Callable[[str], Any] | None = None, now: int | None = None,
    expected_workflow_digest: str | None = None,
    runner_macos_version: str | None = None,
) -> bool:
    """Read PR/comments twice; all failures mean hosted CI should run."""
    try:
        if not workflow_scope_supported():
            return False
        if fetch is None:
            token = os.environ.get("GH_TOKEN") or macos_github.gh_token()

            def fetch_api(path: str) -> Any:
                return macos_github.api_request(token, "GET", path)

            fetch = fetch_api
        pr_path = f"repos/{repository}/pulls/{number}"
        repo_path = f"repos/{repository}"
        comments_base = f"repos/{repository}/issues/{number}/comments?per_page=100&page="

        def read_comments() -> list[Any]:
            all_comments: list[Any] = []
            page = 1
            while True:
                page_comments = fetch(comments_base + str(page))
                if not isinstance(page_comments, list) or len(page_comments) > 100:
                    raise EvidenceError("PR comments response is incomplete")
                all_comments.extend(page_comments)
                if len(page_comments) < 100:
                    return all_comments
                page += 1

        repo_first = fetch(repo_path)
        owner_login = canonical_owner(repo_first, repository)
        pr_first = fetch(pr_path)
        base_sha, head_sha = validate_pr(pr_first, repository, number)
        if (expected_base and base_sha != expected_base) or (expected_head and head_sha != expected_head):
            return False
        compare_first = fetch(f"repos/{repository}/compare/{base_sha}...{head_sha}")
        if not base_is_merged(compare_first, base_sha):
            return False
        comments_first = read_comments()
        repo_second = fetch(repo_path)
        if canonical_owner(repo_second, repository).lower() != owner_login.lower():
            return False
        pr_second = fetch(pr_path)
        if validate_pr(pr_second, repository, number) != (base_sha, head_sha):
            return False
        compare_second = fetch(f"repos/{repository}/compare/{base_sha}...{head_sha}")
        if canonical(compare_first) != canonical(compare_second) or not base_is_merged(compare_second, base_sha):
            return False
        comments_second = read_comments()
        if canonical(comments_first) != canonical(comments_second):
            return False
        digest = expected_workflow_digest or macos_workflow_identity.workflow_digest()
        timestamp = int(time.time()) if now is None else now
        candidates = []
        for comment in comments_first:
            payload = parse_comment(comment)
            if payload is None:
                continue
            if (
                payload.get("repository", "").lower() == repository.lower()
                and payload.get("pull_request") == number
                and payload.get("base_sha") == base_sha
                and payload.get("head_sha") == head_sha
                and payload.get("workflow_sha256") == digest
                and payload.get("scope_sha256") == scope_digest(digest)
                and not is_expired_receipt(comment, payload, timestamp)
            ):
                candidates.append(comment)
        # Missing, stale, or ambiguous proof should take the hosted path without
        # waiting on the optional official-manifest lookup.
        if len(candidates) != 1:
            return False
        candidate_payload = parse_comment(candidates[0])
        if candidate_payload is None or not isinstance(candidate_payload.get("tools"), dict):
            return False
        try:
            validate_pinned_tools(candidate_payload["tools"])
        except EvidenceError:
            return False
        macos_version = candidate_payload["tools"].get("macos")
        if not isinstance(macos_version, str):
            return False
        if runner_macos_version is not None:
            if not is_supported_macos(runner_macos_version) or not macos_proof_matches_host(macos_version, runner_macos_version):
                return False
        stable_versions = macos_rust_manifest.fetch_stable_manifest_versions()
        rust_proof = macos_rust_proof.fetch_official_rust_component_proof()
        host_tool_proof = macos_host.fetch_official_host_tool_proof(macos_version, github_get=fetch)
        just_release_metadata = validate_just_release_metadata(
            fetch(f"repos/{JUST_RELEASE_REPOSITORY}/releases/latest")
        )
        bun_release = fetch(
            f"repos/{BUN_RELEASE_REPOSITORY}/releases/tags/{BUN_RELEASE_TAG}"
        )
        bun_metadata = validate_bun_release_metadata(bun_release)
        bun_binding = materialize_trusted_bun(bun_release, download_bun_asset(bun_metadata))
        first = accepted_comment(
            comments_first, repository, number, base_sha, head_sha, digest, timestamp, owner_login,
            stable_versions, just_release_metadata, bun_binding, rust_proof, host_tool_proof,
        )
        second = accepted_comment(
            comments_second, repository, number, base_sha, head_sha, digest, timestamp, owner_login,
            stable_versions, just_release_metadata, bun_binding, rust_proof, host_tool_proof,
        )
        return first is not None and second is not None and canonical(first) == canonical(second)
    except Exception:
        return False
