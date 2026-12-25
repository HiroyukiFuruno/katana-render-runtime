"""Policy and Git/GitHub helpers for the release target gate."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
from dataclasses import dataclass
from urllib import error, request

from release_target_manifest import (
    release_manifest_sha256 as release_manifest_sha256,
    release_tree_matches as release_tree_matches,
    rewrite_required_release_manifest as rewrite_required_release_manifest,
    update_required_release_manifest as update_required_release_manifest,
)

PUBLISHED_V0422_SNAPSHOT = "185d056de67282a4056729296e57c164a6a343d6"
PUBLISHED_V0422_RELEASE_MANIFEST_SHA256 = "1ddeddc37c0735a7278755f26f8985aee9176fc978b437766d57be7d0e342d9e"
PUBLISHED_V0426_SNAPSHOT = "e48463b05508d2562193407d2147633b5e546f5c"
PUBLISHED_V0427_SNAPSHOT = "c2bb1dea0b958e92a2b617ffff12850b11e3c032"
REQUIRED_LATEST_RELEASE = "v0.4.27"
REQUIRED_TARGET_RELEASE = "v0.4.28"
REQUIRED_RELEASE_COMMITS = (
    "7eb7d56a24e2aa4eff4f36c37974d5a480bd36b4",
    "ff81f0f63115ab3bdb8c7277ff96348389659b20",
    "c1da9fc88e80b30c925692ac455b6f1cbbaf53ad",
    "228f6d2c0cae25098ef176ad3522d9051722ac82",
    "0e241f1f7bab201f21990c0609655c6c446a227e",
    "5fa4998304e97919b2df720f5311915524f129f7",
)
REQUIRED_RELEASE_SOURCE_COMMITS = (PUBLISHED_V0427_SNAPSHOT, *REQUIRED_RELEASE_COMMITS)
REQUIRED_RELEASE_CANDIDATE_ANCESTORS = (PUBLISHED_V0427_SNAPSHOT, *REQUIRED_RELEASE_COMMITS)
REQUIRED_RELEASE_BASE = PUBLISHED_V0427_SNAPSHOT
REQUIRED_RELEASE_MANIFEST_SHA256 = "dc45e8af76259f2913eb089d6cc8af188293f1d1193c9b2ef9bafb4ff305ad4e"
RELEASE_VALIDATION_SNAPSHOT = "b7140b2d3ec57e9e9c5b660b7d6f28060a343314"
RELEASE_GATE_PATHS = frozenset({
    "scripts/release/release_target_core.py",
})
REQUIRED_RELEASE_MANIFEST_PATTERN = re.compile(
    r'^REQUIRED_RELEASE_MANIFEST_SHA256 = "[0-9a-f]{64}"$', re.MULTILINE
)
RELEASE_VALIDATION_SNAPSHOT_PATTERN = re.compile(
    r'^RELEASE_VALIDATION_SNAPSHOT = "[0-9a-f]{40}"$', re.MULTILINE
)


@dataclass(frozen=True, order=True)
class StableVersion:
    major: int
    minor: int
    patch: int

    @classmethod
    def parse(cls, value: str) -> StableVersion:
        match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", value.strip())
        if match is None:
            raise ValueError(f"expected vX.Y.Z, got {value!r}")
        return cls(*(int(it) for it in match.groups()))

    def tag(self) -> str:
        return f"v{self.major}.{self.minor}.{self.patch}"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target-version", required=True)
    parser.add_argument("--latest-version")
    parser.add_argument("--repo", default="HiroyukiFuruno/katana-render-runtime")
    parser.add_argument("--remote", default="origin")
    parser.add_argument("--head-ref", default="HEAD")
    parser.add_argument("--print-release-manifest", action="store_true")
    parser.add_argument("--update-release-manifest", action="store_true")
    return parser.parse_args()


def request_headers() -> dict[str, str]:
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "katana-render-runtime-release-target-check"}
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def latest_github_release(repo: str) -> StableVersion | None:
    api_request = request.Request(f"https://api.github.com/repos/{repo}/releases/latest", headers=request_headers())
    try:
        with request.urlopen(api_request, timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except error.HTTPError as github_error:
        if github_error.code == 404:
            return None
        raise
    if payload.get("draft") or payload.get("prerelease"):
        return None
    return StableVersion.parse(str(payload["tag_name"]))


def latest_remote_tag(remote: str) -> StableVersion | None:
    result = subprocess.run(["git", "ls-remote", "--tags", remote, "refs/tags/v[0-9]*.[0-9]*.[0-9]*"], check=True, text=True, stdout=subprocess.PIPE)
    versions: list[StableVersion] = []
    for line in result.stdout.splitlines():
        tag_name = line.split(maxsplit=1)[1].removeprefix("refs/tags/").removesuffix("^{}")
        try:
            versions.append(StableVersion.parse(tag_name))
        except ValueError:
            continue
    return max(versions) if versions else None


def resolve_head_commit(head_ref: str) -> str | None:
    head = subprocess.run(["git", "rev-parse", "--verify", "--end-of-options", f"{head_ref}^{{commit}}"], check=False, capture_output=True, text=True)
    resolved = head.stdout.strip()
    if head.returncode or not re.fullmatch(r"[0-9a-f]{40}", resolved) or (head.stdout and not head.stdout.endswith("\n")):
        return None
    return resolved


def missing_required_commits(head_ref: str, required_commits: tuple[str, ...] = REQUIRED_RELEASE_CANDIDATE_ANCESTORS) -> list[str]:
    if not required_commits or any(re.fullmatch(r"[0-9a-f]{40}", commit) is None for commit in required_commits):
        return list(required_commits)
    resolved = resolve_head_commit(head_ref)
    if resolved is None:
        return list(required_commits)
    result = subprocess.run(["git", "rev-list", "--end-of-options", *required_commits, f"^{resolved}"], check=False, capture_output=True, text=True)
    lines = result.stdout.splitlines()
    if result.returncode or (result.stdout and not result.stdout.endswith("\n")) or any(re.fullmatch(r"[0-9a-f]{40}", line) is None for line in lines):
        return list(required_commits)
    unreachable = set(lines)
    return [commit for commit in required_commits if commit in unreachable]
