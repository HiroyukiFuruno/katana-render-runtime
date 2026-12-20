from __future__ import annotations

from pathlib import Path
from typing import Any
import json
import tempfile
import time

import macos_github
from macos_comments import is_expired_receipt, parse_comment
from macos_github import publish_attestation_comment, read_comments_api
from macos_model import EvidenceError, canonical
from macos_policy import MARKER
from macos_verify import verify_from_api


def publish_receipt(
    token: str, repository: str, number: int, owner: str, base_sha: str,
    head_sha: str, before_workflow: str, payload: dict[str, Any],
) -> int:
    # 旧headの証跡は残し、現在世代だけ重複投稿を防ぐ。
    comments = read_comments_api(token, repository, number)
    generation_keys = ("repository", "pull_request", "base_sha", "head_sha", "workflow_sha256", "scope_sha256")
    current_comments = []
    for comment in comments:
        if not isinstance(comment, dict) or not isinstance(comment.get("body"), str) or not comment["body"].startswith(MARKER):
            continue
        existing = parse_comment(comment)
        if existing is None:
            raise EvidenceError("malformed comment uses the evidence marker")
        same_generation = all(existing.get(key) == payload[key] for key in generation_keys)
        if same_generation:
            user = comment.get("user")
            if not isinstance(user, dict) or user.get("login", "").lower() != owner.lower() or comment.get("author_association") != "OWNER":
                raise EvidenceError("ambiguous non-owner comment uses the current evidence marker")
            if is_expired_receipt(comment, existing, int(time.time())):
                continue
            if verify_from_api(
                repository, number, expected_base=base_sha, expected_head=head_sha,
                fetch=lambda path: macos_github.api_request(token, "GET", path),
                expected_workflow_digest=before_workflow,
            ):
                print("A fresh attestation for this PR generation is already published.")
                return 0
            current_comments.append(comment)
    if current_comments:
        raise EvidenceError("a proof already exists for this PR generation")
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".json", delete=False) as body_file:
        json.dump({"body": MARKER + "\n" + canonical(payload).decode()}, body_file, separators=(",", ":"))
        body_path = Path(body_file.name)
    try:
        result = publish_attestation_comment(repository, number, body_path)
    finally:
        body_path.unlink(missing_ok=True)
    posted = json.loads(result.stdout)
    posted_user = posted.get("user") if isinstance(posted, dict) else None
    if (
        not isinstance(posted_user, dict) or posted_user.get("login", "").lower() != owner.lower()
        or posted.get("author_association") != "OWNER"
    ):
        raise EvidenceError("posted attestation author is not the repository owner")
    posted_comment_id = posted.get("id")
    if not isinstance(posted_comment_id, int) or not verify_from_api(
        repository, number, expected_base=base_sha, expected_head=head_sha,
        fetch=lambda path: macos_github.api_request(token, "GET", path),
        expected_workflow_digest=before_workflow,
    ):
        raise EvidenceError("published attestation did not pass an independent read")
    return 0
