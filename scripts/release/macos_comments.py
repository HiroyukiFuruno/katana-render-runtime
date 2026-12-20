from __future__ import annotations

from typing import Any
import json

from macos_commands import scope_digest
from macos_github import iso_timestamp
from macos_model import EvidenceError
from macos_payload import valid_payload
from macos_policy import FRESHNESS_SECONDS, MARKER


def parse_comment(comment: Any) -> dict[str, Any] | None:
    if not isinstance(comment, dict) or not isinstance(comment.get("body"), str):
        return None
    body = comment["body"]
    if not body.startswith(MARKER + "\n"):
        return None
    try:
        payload = json.loads(body[len(MARKER) + 1 :], object_pairs_hook=reject_duplicate_keys)
    except (json.JSONDecodeError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def is_expired_receipt(comment: dict[str, Any], payload: dict[str, Any], now: int) -> bool:
    try:
        completed = iso_timestamp(payload.get("completed_at"))
        created = iso_timestamp(comment.get("created_at"))
        updated = iso_timestamp(comment.get("updated_at"))
        return (
            created == updated and abs(completed - created) <= 300
            and now > completed and now - completed > FRESHNESS_SECONDS
        )
    except EvidenceError:
        return False


def accepted_comment(comments: Any, *args: Any) -> dict[str, Any] | None:
    if not isinstance(comments, list):
        return None
    marked = []
    for comment in comments:
        if isinstance(comment, dict) and isinstance(comment.get("body"), str) and comment["body"].startswith(MARKER):
            marked.append(comment)
    if not marked:
        return None
    (
        repository, number, base_sha, head_sha, workflow_hash, now, owner_login,
        stable_versions, just_release_metadata, bun_binding, rust_proof, host_tool_proof,
    ) = args
    current: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for comment in marked:
        payload = parse_comment(comment)
        if payload is None:
            return None
        # 旧headの証跡は履歴として残し、現在世代の重複だけを拒否する。
        if (
            payload.get("repository", "").lower() == repository.lower()
            and payload.get("pull_request") == number
            and payload.get("base_sha") == base_sha
            and payload.get("head_sha") == head_sha
            and payload.get("workflow_sha256") == workflow_hash
            and payload.get("scope_sha256") == scope_digest(workflow_hash)
        ):
            if not is_expired_receipt(comment, payload, now):
                current.append((comment, payload))
    if len(current) != 1:
        return None
    comment, payload = current[0]
    return comment if valid_payload(
        comment, payload, repository, number, base_sha, head_sha, workflow_hash, now, owner_login,
        stable_versions, just_release_metadata, bun_binding,
        rust_proof, host_tool_proof,
    ) else None
