from __future__ import annotations

import local_html_performance_evidence as local_html
import hashlib
import io
import json
import os
import unittest
import warnings
import zipfile
from pathlib import Path
from typing import cast
from unittest.mock import patch
import html_performance_remote_evidence as remote_evidence
import html_performance_attestation as attestation
import verify_html_performance_evidence as canonical_gate
from performance_test_bindings import patch_evidence
from performance_gate_fixture import JsonObject
from proof_performance_evidence import PerformanceEvidenceTest
from performance_gate_fixture import gate
from performance_json_fixture import json_object_at


class PerformanceAcquisitionTestFixture(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture: PerformanceEvidenceTest = PerformanceEvidenceTest(
            "test_equal_all_three_viewports_pass_with_diagnostic_acceptance_false"
        )
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.repository: str = "owner/repo"
        self.destination: Path = self.fixture.root.parent / "acquired"
        self.calls: list[str] = []

    def acquire_case(self, case: str) -> None:
        run: JsonObject = {"run_started_at": "2026-10-10T01:00:00Z", "id": 101, "head_sha": self.fixture.head, "head_repository": {"full_name": self.repository}, "path": ".github/workflows/test-and-build.yml", "status": "completed", "conclusion": "success", "run_attempt": 1}
        if case == "pending":
            run["status"] = "in_progress"
        elif case == "failed":
            run["conclusion"] = "failure"
        elif case == "foreign_repository":
            json_object_at(run, "head_repository")["full_name"] = "foreign/repo"
        producer = case.startswith("producer_")
        manual_local = case.startswith("manual_local_")
        master_local = case.startswith("master_local_")
        if master_local:
            run.update(event="push", head_branch="master")
        if manual_local:
            run.update(event="pull_request", repository={"full_name": self.repository},
                       pull_requests=[{"number": 7, "head": {"sha": self.fixture.head},
                                       "base": {"sha": "b" * 40}}])
            if case == "manual_local_wrong_head":
                json_object_at(run, "pull_requests", 0, "head")["sha"] = "c" * 40
            if case == "manual_local_no_pr":
                run["pull_requests"] = []
            if case == "manual_local_multiple_pr":
                run["pull_requests"] = [json_object_at(run, "pull_requests", 0)] * 2
            if case == "manual_local_wrong_repo":
                run["repository"] = {"full_name": "foreign/repo"}
            if case == "manual_local_push":
                run["event"] = "push"
        environment: dict[str, str] = {}
        if producer:
            run.update(head_sha="a" * 40, status="in_progress", conclusion=None, event="pull_request", repository={"full_name": self.repository}, pull_requests=[{"number": 7, "head": {"sha": self.fixture.head}, "base": {"sha": "b" * 40}}])
            if case == "producer_wrong_head":
                json_object_at(run, "pull_requests", 0, "head")["sha"] = "c" * 40
            event_path = self.fixture.root.parent / "event.json"
            event_path.write_text(json.dumps({"pull_request": {"number": 7, "draft": False, "head": {"sha": self.fixture.head, "ref": "release/v0.4.24", "repo": {"full_name": self.repository}}, "base": {"sha": "b" * 40, "ref": "master"}}}))
            environment = {"GITHUB_JOB": "preflight", "GITHUB_EVENT_NAME": "pull_request", "GITHUB_EVENT_PATH": str(event_path), "GITHUB_RUN_ID": "101", "GITHUB_RUN_ATTEMPT": "1"}
            if case == "producer_wrong_job":
                environment["GITHUB_JOB"] = "release"
        if case.endswith("invalid_calendar"):
            run["run_started_at"] = "2026-02-30T01:00:00Z"
        downloaded = False
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as zipped:
            for file in sorted(self.fixture.bundle.rglob("*")):
                if file.is_file():
                    relative = str(file.relative_to(self.fixture.bundle))
                    content = file.read_bytes()
                    if case == "remote_wrong_head" and relative == "bundle.json":
                        document = json.loads(content)
                        document["head"] = "c" * 40
                        content = json.dumps(document).encode()
                    elif case == "remote_changed_payload" and relative != "bundle.json":
                        content = b"modified"
                    zipped.writestr(relative, content)
            if case == "zip_traversal":
                zipped.writestr("../escape", b"bad")
            elif case == "duplicate_zip":
                # 故意の重複ZIPを検証するため、fixture作成時の警告だけを抑える。
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", UserWarning)
                    zipped.writestr("bundle.json", b"duplicate")
            elif case == "remote_extra_file":
                zipped.writestr("extra", b"unexpected")
        archive = buffer.getvalue()
        self.artifact_digest: str = "sha256:" + hashlib.sha256(archive).hexdigest()
        artifact: JsonObject = {"id": 202, "name": f"html-performance-paired-{self.fixture.head}-101-1", "expired": False, "digest": self.artifact_digest}
        if case == "digest_mismatch":
            artifact["digest"] = "sha256:" + "0" * 64
        actual_output = gate.subprocess.check_output

        def synthetic_api(args: list[str], **kwargs: object) -> bytes:
            nonlocal downloaded
            if args[0] != "gh":
                return cast(bytes, actual_output(args, **kwargs))
            path = args[2]
            self.calls.append(path)
            if "workflows/test-and-build.yml/runs?" in path:
                payload = {"total_count": 1, "workflow_runs": [run]}
                if case == "older_run_rerun":
                    payload = {"total_count": 2, "workflow_runs": [run, {**run, "id": 99, "run_attempt": 2, "run_started_at": "2026-10-10T02:00:00Z", "status": "in_progress"}]}
                if downloaded and case.endswith(("new_pending", "new_success", "same_id_rerun", "same_second")):
                    new: JsonObject = {**run, "id": 102, "run_started_at": "2026-10-10T02:00:00Z"}
                    if case.endswith("new_pending"):
                        new.update(status="in_progress", conclusion=None)
                    elif case.endswith("new_success"):
                        new.update(status="completed", conclusion="success")
                    elif case.endswith("same_id_rerun"):
                        new.update(id=101, run_attempt=2)
                    else:
                        new.update(run_started_at=run["run_started_at"], status="in_progress", conclusion=None)
                    payload = {"total_count": 1, "workflow_runs": [new]} if case.endswith("same_id_rerun") else {"total_count": 2, "workflow_runs": [run, new]}
            elif path.endswith("/attempts/1/jobs?per_page=100"):
                jobs: list[JsonObject] = [{"name": name, "run_id": 101, "status": "completed", "conclusion": "success"} for name in ("Test and Build (ubuntu-latest, linux64)", "Test and Build (mac-arm64)", "Test and Build (windows-latest, win64)", "Native paired HTML time and RSS nonregression")]
                if case in {"producer_skipped_dependency", "producer_local_skipped_dependency",
                            "manual_local_skipped_dependency"}:
                    jobs[-1]["conclusion"] = "skipped"
                if case in {"producer_local_success", "manual_local_success", "master_local_success",
                            "master_local_invalid"}:
                    jobs[-1]["steps"] = [{"name": "Report local HTML performance evidence",
                                          "conclusion": "success"}]
                payload = {"total_count": len(jobs), "jobs": jobs}
            elif path.endswith("/artifacts?per_page=100"):
                payload = {"total_count": 1, "artifacts": [artifact]}
            elif path.endswith("/202/zip"):
                downloaded = True
                return archive
            elif path.endswith("/runs/101"):
                payload = dict(run)
                if case == "run_attempt_changed":
                    payload["run_attempt"] = 2
            else:
                raise AssertionError(f"unexpected synthetic API request: {args}")
            return json.dumps(payload).encode()

        first = gate.read_json(self.fixture.expected_paths[0])
        candidate = gate._object(gate._object(first["arms"], "fixture arms")["candidate"], "candidate arm")
        candidate_build = {"binarySha256": candidate["binary_sha256"],
                           "sourceSnapshotSha256": candidate["source_snapshot_sha256"]}
        with patch.object(gate.subprocess, "check_output", synthetic_api), \
             patch.object(local_html, "verify_from_api", return_value=(case.startswith("producer_local")
                 or (manual_local and case not in {"manual_local_expired", "manual_local_api_failure"}))), \
             patch.object(local_html, "verify_merged_from_api", create=True,
                          return_value=case == "master_local_success"), \
             patch.object(attestation, "verify_remote_attestation"), \
             patch.object(remote_evidence, "validate_producer_verification_receipt", return_value={}), \
             patch_evidence(canonical_gate, "_require_catalog_attempt_set"), \
             patch.object(remote_evidence, "validate_remote_candidate_build", return_value=candidate_build), \
             patch.object(remote_evidence, "validate_remote_history_baseline"), \
             patch_evidence(canonical_gate, "_verify", return_value={}), \
             patch_evidence(canonical_gate, "_require_formal_release_result"):
            if producer:
                with patch.dict(os.environ, environment):
                    gate.acquire(self.destination, self.fixture.root, self.repository, True)
            else:
                gate.acquire(self.destination, self.fixture.root, self.repository)

    def assert_download_race_rejected(self, case: str) -> None:
        with self.assertRaises(ValueError):
            self.acquire_case(case)
        self.assertEqual(sum("workflows/test-and-build.yml/runs?" in path for path in self.calls), 2)
        self.assertFalse((self.destination / "acquisition.json").exists())

    def assert_invalid_calendar_rejected(self, case: str) -> None:
        with self.assertRaisesRegex(ValueError, "generation start time"):
            self.acquire_case(case)
        self.assertFalse(self.destination.exists())
