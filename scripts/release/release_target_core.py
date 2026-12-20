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
REQUIRED_LATEST_RELEASE = "v0.4.26"
REQUIRED_TARGET_RELEASE = "v0.4.27"
REQUIRED_RELEASE_COMMITS = (
    "a493aa05292f733f3c89e08c9711799740786cd6",
    "5b06b3747b49de5c4ddf045635351f2689956a2c",
    "8ad8adc69184a6e979ca10e35d1f75fedfe9ba8a",
    "9d2c0aece3217f1eb0a91c552b5a9cad7b2a406b",
    "5ba7a7d57e5fd571350747e488cd00381b072c85",
    "acd1beb963a9349217f949081ac5dfa6335a2693",
)
REQUIRED_RELEASE_SOURCE_COMMITS = (PUBLISHED_V0426_SNAPSHOT, *REQUIRED_RELEASE_COMMITS)
REQUIRED_RELEASE_CANDIDATE_ANCESTORS = (PUBLISHED_V0426_SNAPSHOT, *REQUIRED_RELEASE_COMMITS)
REQUIRED_RELEASE_BASE = PUBLISHED_V0426_SNAPSHOT
REQUIRED_RELEASE_MANIFEST_SHA256 = "63dc3d96be45c8510bdfe2888fc8f728fe92363d5377e6285e20ff649bf190d3"
RELEASE_VALIDATION_SNAPSHOT = "acd1beb963a9349217f949081ac5dfa6335a2693"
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
