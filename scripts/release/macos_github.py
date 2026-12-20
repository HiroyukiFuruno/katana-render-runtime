from __future__ import annotations

from datetime import datetime
from datetime import timezone
from pathlib import Path
from typing import Any
from urllib import error
from urllib import request
import json
import subprocess

import macos_policy
from macos_model import EvidenceError, canonical
from macos_policy import SHA_RE


def read_comments_api(token: str, repository: str, number: int) -> list[Any]:
    comments: list[Any] = []
    page = 1
    while True:
        values = api_request(
            token, "GET", f"repos/{repository}/issues/{number}/comments?per_page=100&page={page}"
        )
        if not isinstance(values, list) or len(values) > 100:
            raise EvidenceError("PR comments response is invalid")
        comments.extend(values)
        if len(values) < 100:
            return comments
        page += 1


def gh_token() -> str:
    # GH_HOSTの既定値に左右されず、公開GitHubの認証を使う。
    result = subprocess.run(
        ["gh", "auth", "token", "--hostname", "github.com"],
        check=True, text=True, capture_output=True,
    )
    token = result.stdout.strip()
    if not token:
        raise EvidenceError("gh auth token returned an empty token")
    return token


def publish_attestation_comment(repository: str, number: int, body_path: Path) -> subprocess.CompletedProcess[str]:
    # GH_HOSTの既定値に左右されず、検証済みの公開GitHubへ証跡を投稿する。
    return subprocess.run(
        ["gh", "api", "--hostname", "github.com", f"repos/{repository}/issues/{number}/comments",
         "--method", "POST", "--input", str(body_path)],
        cwd=macos_policy.ROOT, check=True, text=True, capture_output=True,
    )


def api_request(token: str, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "katana-render-runtime-local-macos-evidence",
    }
    data = canonical(body) if body is not None else None
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = request.Request(f"https://api.github.com/{path}", data=data, headers=headers, method=method)
    try:
        with request.urlopen(req, timeout=20) as response:
            return json.loads(response.read().decode("utf-8"))
    except (error.URLError, error.HTTPError, TimeoutError, OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise EvidenceError("GitHub API request failed") from exc


def canonical_owner(repo_payload: Any, repository: str) -> str:
    if not isinstance(repo_payload, dict):
        raise EvidenceError("repository API response is invalid")
    owner = repo_payload.get("owner")
    if not isinstance(owner, dict):
        raise EvidenceError("repository owner is invalid")
    login = owner.get("login")
    if not isinstance(login, str) or not login.strip():
        raise EvidenceError("repository owner is invalid")
    if repo_payload.get("full_name", "").lower() != repository.lower():
        raise EvidenceError("repository identity changed")
    return login


def base_is_merged(compare_payload: Any, base_sha: str) -> bool:
    if not isinstance(compare_payload, dict):
        return False
    merge_base = compare_payload.get("merge_base_commit")
    return isinstance(merge_base, dict) and merge_base.get("sha") == base_sha


def validate_pr(value: Any, repository: str, number: int, *,
                merge_head: str | None = None) -> tuple[str, str]:
    state = "open" if merge_head is None else "closed"
    if not isinstance(value, dict) or value.get("number") != number or value.get("state") != state:
        raise EvidenceError("pull request identity or state is invalid")
    if merge_head is not None and (value.get("merged") is not True or value.get("draft") is not False
                                   or value.get("merge_commit_sha") != merge_head):
        raise EvidenceError("merged pull request identity is invalid")
    base, head = value.get("base"), value.get("head")
    if not isinstance(base, dict) or not isinstance(head, dict):
        raise EvidenceError("pull request SHAs are missing")
    base_sha, head_sha = base.get("sha"), head.get("sha")
    base_repo, head_repo = base.get("repo"), head.get("repo")
    if (
        not isinstance(base_sha, str) or SHA_RE.fullmatch(base_sha) is None
        or not isinstance(head_sha, str) or SHA_RE.fullmatch(head_sha) is None
        or not isinstance(base_repo, dict) or base_repo.get("full_name", "").lower() != repository.lower()
        or not isinstance(head_repo, dict) or head_repo.get("full_name", "").lower() != repository.lower()
        or base.get("ref") != "master"
    ):
        raise EvidenceError("pull request repository or SHA does not match")
    return base_sha, head_sha


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def iso_timestamp(value: Any) -> int:
    if not isinstance(value, str):
        raise EvidenceError("timestamp is missing")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise EvidenceError("timestamp is invalid") from exc
    if parsed.tzinfo is None:
        raise EvidenceError("timestamp has no timezone")
    return int(parsed.timestamp())
