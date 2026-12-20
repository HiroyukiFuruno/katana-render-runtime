from __future__ import annotations
from just_source import read_justfile
import copy
import importlib.util
from pathlib import Path
from typing import cast
import unittest

JsonObject = dict[str, object]

def json_object(value: object) -> JsonObject:
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        raise TypeError("fixture value is not a JSON object")
    return value


def object_at(parent: JsonObject, key: str) -> JsonObject:
    return json_object(parent[key])

def array_at(parent: JsonObject, key: str) -> list[object]:
    value = parent[key]
    if not isinstance(value, list):
        raise TypeError("fixture value is not a JSON array")
    return value


def increment_integer(parent: JsonObject, key: str, amount: int = 1) -> None:
    value = parent[key]
    if type(value) is not int:
        raise TypeError("fixture value is not an integer")
    parent[key] = value + amount


spec = importlib.util.spec_from_file_location(
    "release_context", Path(__file__).with_name("verify_completed_release_context.py")
)
if spec is None or spec.loader is None:
    raise ImportError("release-context module spec is unavailable")
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)
REPO = "Owner/repository"
HEAD = "a" * 40
PR_HEAD = "b" * 40
TREE = "c" * 40
BASE_SHA = "e" * 40
PR_HEAD_TREE = TREE
BASE = "repos/" + REPO


class CompletedReleaseContextBase(unittest.TestCase):
    merge_run: JsonObject
    pull: JsonObject
    preflight: JsonObject
    jobs: list[JsonObject]
    responses: dict[str, object]

    def setUp(self) -> None:
        repo = {"full_name": REPO}
        self.merge_run = {
            "run_started_at": "2026-10-10T01:00:00Z",
            "id": 20,
            "run_attempt": 1,
            "workflow_id": 2,
            "path": gate.CI_PATH,
            "head_sha": HEAD,
            "head_branch": "master",
            "event": "push",
            "status": "completed",
            "conclusion": "success",
            "repository": repo,
            "head_repository": repo,
        }
        self.pull = {
            "number": 7,
            "state": "closed",
            "merged": True,
            "merged_at": "2026-10-10T01:00:00Z",
            "draft": False,
            "merge_commit_sha": HEAD,
            "head": {"ref": "release/v0.4.24", "sha": PR_HEAD, "repo": repo},
            "base": {"ref": "master", "sha": BASE_SHA, "repo": repo},
        }
        self.preflight = {
            "workflow_id": 2,
            "head_sha": "d" * 40,
            "head_branch": "release/v0.4.24",
            "event": "pull_request",
            "id": 19,
            "run_attempt": 1,
            "run_started_at": "2026-10-10T00:00:00Z",
            "path": gate.CI_PATH,
            "repository": repo,
            "head_repository": repo,
            "status": "completed",
            "conclusion": "success",
            "pull_requests": [{"number": 7, "head": {"sha": PR_HEAD}}],
        }
        self.jobs = [
            {
                "name": name,
                "run_id": 20,
                "head_sha": HEAD,
                "status": "completed",
                "conclusion": "success",
            }
            for name in (*gate.NATIVE_JOBS, gate.PAIRED_JOB)
        ]
        self.responses = {
            f"{BASE}/actions/workflows/test-and-build.yml": {
                "id": 2,
                "path": gate.CI_PATH,
                "state": "active",
            },
            f"{BASE}/actions/workflows/test-and-build.yml/runs?head_sha={HEAD}&per_page=100&page=1": {
                "total_count": 1,
                "workflow_runs": [self.merge_run],
            },
            f"{BASE}/commits/{HEAD}/pulls?per_page=100&page=1": [self.pull],
            f"{BASE}/pulls/7": self.pull,
            f"{BASE}/actions/runs/20/attempts/1/jobs?per_page=100&page=1": {
                "total_count": 4,
                "jobs": self.jobs,
            },
            f"{BASE}/actions/workflows/test-and-build.yml/runs?event=pull_request&branch=release/v0.4.24&per_page=100&page=1": {
                "total_count": 1,
                "workflow_runs": [self.preflight],
            },
            f"{BASE}/actions/runs/19/attempts/1/jobs?per_page=100&page=1": {
                "total_count": 1,
                "jobs": [
                    {
                        "name": "preflight",
                        "run_id": 19,
                        "head_sha": "d" * 40,
                        "status": "completed",
                        "conclusion": "success",
                    }
                ],
            },
            f"{BASE}/git/commits/{HEAD}": {
                "sha": HEAD,
                "tree": {"sha": TREE},
                "parents": [{"sha": BASE_SHA}, {"sha": PR_HEAD}],
            },
            f"{BASE}/git/commits/{PR_HEAD}": {"sha": PR_HEAD, "tree": {"sha": PR_HEAD_TREE}},
            f"{BASE}/actions/runs/20": self.merge_run,
            f"{BASE}/actions/runs/19": self.preflight,
        }

    def fetch(self, path: str) -> object:
        return copy.deepcopy(self.responses[path])

    def response_object(self, path: str) -> JsonObject:
        return json_object(self.responses[path])

    def response_array(self, path: str, key: str) -> list[object]:
        return array_at(self.response_object(path), key)

    def response_items(self, path: str) -> list[object]:
        value = self.responses[path]
        if not isinstance(value, list):
            raise TypeError("fixture value is not a JSON array")
        return value

    def reject_mutations(
        self, payload: JsonObject, variants: tuple[tuple[str, object], ...]
    ) -> None:
        for key, value in variants:
            with self.subTest(key=key):
                original = payload[key]
                payload[key] = value
                with self.assertRaises(ValueError):
                    self.verify()
                payload[key] = original

    def verify(
        self,
        run_id: int | None = None,
        run_attempt: int | None = None,
        automatic: bool = False,
    ) -> dict[str, object]:
        return json_object(
            gate.verify(self.fetch, REPO, HEAD, run_id, run_attempt, automatic)
        )

    def binding(self) -> tuple[int, str, str]:
        return cast(tuple[int, str, str], gate.verified_merged_pr_binding(self.fetch, REPO, HEAD))


class ReleaseCompletionRoutingBase(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).parents[2]
        self.ci = (self.root / ".github/workflows/test-and-build.yml").read_text()
        self.release = (self.root / ".github/workflows/release.yml").read_text()
        self.preflight = (self.root / ".github/workflows/release-preflight.yml").read_text()
        self.retry = (self.root / ".github/workflows/release-publish-retry.yml").read_text()
        self.justfile = read_justfile(self.root)
