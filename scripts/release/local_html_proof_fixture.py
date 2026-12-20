from __future__ import annotations

from html_performance_memory_policy import CURRENT_ACCEPTANCE_POLICY_VERSION
import datetime
import json
import local_html_performance_evidence as proof
import unittest


class LocalHtmlProofCase(unittest.TestCase):
    def setUp(self) -> None:
        self.now = 1800000000
        timestamp = datetime.datetime.fromtimestamp(self.now, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.workflow = "a" * 64
        self.payload = {"schema": proof.SCHEMA, "repository": "owner/repo", "pull_request": 3,
            "base_sha": "b" * 40, "head_sha": "c" * 40, "workflow_sha256": self.workflow,
            "scope_sha256": proof.scope(self.workflow), "completed_at": timestamp, "command": proof.COMMAND,
            "bundle_manifest_sha256": "d" * 64, "result_sha256": "e" * 64,
            "conditions": 84, "candidate_conditions": 84, "checks": 1680,
            "formal_pass": True, "platform": "macos-arm64", "os_version": "27.2",
            "memory_policy_version": CURRENT_ACCEPTANCE_POLICY_VERSION,
            "tools": {"python": "3.13.0", "scipy": "1.18.1", "runtime_sha256": "f" * 64}}
        self.comment: dict[str, object] = {"body": proof.MARKER + "\n" + json.dumps(self.payload),
                        "user": {"login": "owner"}, "author_association": "OWNER",
                        "created_at": timestamp, "updated_at": timestamp}

    def accepted(self, comment: dict[str, object]) -> bool:
        return proof.valid(comment, "owner/repo", 3, "b" * 40, "c" * 40,
                           self.workflow, "owner", self.now)
