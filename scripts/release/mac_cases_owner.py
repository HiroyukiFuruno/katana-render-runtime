from __future__ import annotations

from pathlib import Path
from unittest.mock import patch
import json
import macos_host
import subprocess

from mac_fixture_api import EVIDENCE, comment_body
from mac_fixture_base import EvidenceCase
from mac_fixture_metadata import BASE, HEAD, NOW, REPOSITORY
from mac_fixture_receipt import snapshots, valid_comment


class OwnerEvidenceTest(EvidenceCase):
    def test_gh_token_pins_public_github_when_gh_host_targets_enterprise(self) -> None:
        result = subprocess.CompletedProcess(
            ["gh", "auth", "token", "--hostname", "github.com"], 0, "public-token\n", "",
        )
        with patch.dict(EVIDENCE.os.environ, {"GH_HOST": "enterprise.example"}), patch.object(
            EVIDENCE.subprocess, "run", return_value=result,
        ) as run:
            token = EVIDENCE.gh_token()

        self.assertEqual(token, "public-token")
        self.assertEqual(run.call_args.args[0], ["gh", "auth", "token", "--hostname", "github.com"])

    def test_attestation_publication_pins_github_api_host_when_gh_host_targets_enterprise(self) -> None:
        result = subprocess.CompletedProcess(["gh", "api"], 0, '{"id": 1}', "")
        body_path = Path("/tmp/local-macos-evidence-body.json")
        with patch.dict(EVIDENCE.os.environ, {"GH_HOST": "enterprise.example"}), patch.object(
            EVIDENCE.subprocess, "run", return_value=result,
        ) as run:
            posted = EVIDENCE.publish_attestation_comment(REPOSITORY, 7, body_path)

        self.assertEqual(posted.stdout, '{"id": 1}')
        self.assertEqual(run.call_args.args[0], [
            "gh", "api", "--hostname", "github.com", f"repos/{REPOSITORY}/issues/7/comments",
            "--method", "POST", "--input", str(body_path),
        ])

    def test_rejects_missing_malformed_duplicate_and_non_owner_comments(self) -> None:
        good = valid_comment()
        malformed = {**good, "body": EVIDENCE.MARKER + "\n{"}
        duplicate = [good, {**good, "id": 42}]
        outsider = {**good, "user": {"login": "contributor"}}
        duplicate_keys = {**good, "body": EVIDENCE.MARKER + '\n{"schema":1,"schema":1}'}
        for candidate in (None, malformed, duplicate_keys, duplicate, outsider):
            with self.subTest(candidate=candidate):
                self.assertFalse(EVIDENCE.verify_from_api(
                    REPOSITORY, 7, expected_base=BASE, expected_head=HEAD,
                    fetch=snapshots(candidate), now=NOW, expected_workflow_digest="d" * 64,
                ))

    def test_rejects_head_base_workflow_scope_and_command_mismatches(self) -> None:
        good = valid_comment()
        payload = json.loads(comment_body(good).split("\n", 1)[1])
        mutations = (
            ({"base_sha": "f" * 40}, "d" * 64),
            ({"head_sha": "f" * 40}, "d" * 64),
            ({"scope_sha256": "f" * 64}, "d" * 64),
            ({"commands": payload["commands"][:-1]}, "d" * 64),
            ({"commands": [{**payload["commands"][0], "exit_code": 1}, *payload["commands"][1:]]}, "d" * 64),
            ({"commands": [{**payload["commands"][0], "duration_ms": -1}, *payload["commands"][1:]]}, "d" * 64),
            ({"commands": [{**payload["commands"][0], "log_sha256": ""}, *payload["commands"][1:]]}, "d" * 64),
        )
        for mutation, workflow in mutations:
            changed = {**payload, **mutation}
            comment = {**good, "body": EVIDENCE.MARKER + "\n" + json.dumps(changed)}
            with self.subTest(mutation=mutation):
                self.assertFalse(EVIDENCE.verify_from_api(
                    REPOSITORY, 7, expected_base=BASE, expected_head=HEAD,
                    fetch=snapshots(comment), now=NOW, expected_workflow_digest=workflow,
                ))
        self.assertFalse(EVIDENCE.verify_from_api(
            REPOSITORY, 7, expected_base=BASE, expected_head=HEAD,
            fetch=snapshots(good), now=NOW, expected_workflow_digest="f" * 64,
        ))

    def test_rejects_legacy_or_broad_command_path_receipts(self) -> None:
        good = valid_comment()
        payload = json.loads(comment_body(good).split("\n", 1)[1])
        command = json.loads(payload["tools"]["command_binding"])
        for changed_binding in (
            {key: value for key, value in command.items() if key != "path_policy"},
            {**command, "path_policy": "legacy-broad-install-directories"},
            {**command, "path": command["path"].replace("/usr/bin", "/opt/homebrew/bin:/usr/bin")},
            {**command, "path": command["path"] + ":/opt/homebrew/bin"},
        ):
            tools = {**payload["tools"], "command_binding": json.dumps(changed_binding)}
            changed_payload = {**payload, "tools": tools}
            comment = {**good, "body": EVIDENCE.MARKER + "\n" + json.dumps(changed_payload)}
            with self.subTest(binding=changed_binding):
                self.assertFalse(EVIDENCE.verify_from_api(
                    REPOSITORY, 7, expected_base=BASE, expected_head=HEAD,
                    fetch=snapshots(comment), now=NOW, expected_workflow_digest="d" * 64,
                ))

    def test_old_policy_and_missing_candidates_skip_native_archive_fetch(self) -> None:
        good = valid_comment()
        payload = json.loads(comment_body(good).split("\n", 1)[1])
        command = json.loads(payload["tools"]["command_binding"])
        command["path_policy"] = "isolated-bound-symlinks-plus-os-system-directories-v1"
        old_policy = {**good, "body": EVIDENCE.MARKER + "\n" + json.dumps({
            **payload, "tools": {**payload["tools"], "command_binding": json.dumps(command)},
        })}
        for comment in (None, old_policy):
            with patch.object(macos_host, "fetch_official_host_tool_proof") as fetch_host_tools:
                self.assertFalse(EVIDENCE.verify_from_api(
                    REPOSITORY, 7, expected_base=BASE, expected_head=HEAD,
                    fetch=snapshots(comment), now=NOW, expected_workflow_digest="d" * 64,
                ))
                fetch_host_tools.assert_not_called()


    def test_rejects_expired_or_edited_comment_api_change_or_nonincorporated_base(self) -> None:
        good = valid_comment()
        old = {**good, "created_at": "2027-01-14T07:00:00Z", "updated_at": "2027-01-14T07:00:00Z"}
        edited = {**good, "updated_at": "2027-01-15T09:00:00Z"}
        self.assertFalse(EVIDENCE.verify_from_api(REPOSITORY, 7, expected_base=BASE, expected_head=HEAD,
            fetch=snapshots(old), now=NOW, expected_workflow_digest="d" * 64))
        self.assertFalse(EVIDENCE.verify_from_api(REPOSITORY, 7, expected_base=BASE, expected_head=HEAD,
            fetch=snapshots(edited), now=NOW, expected_workflow_digest="d" * 64))
        self.assertFalse(EVIDENCE.verify_from_api(REPOSITORY, 7, expected_base=BASE, expected_head=HEAD,
            fetch=snapshots(good, changed_second=True), now=NOW, expected_workflow_digest="d" * 64))
        compare = {"merge_base_commit": {"sha": "f" * 40}}
        fetch = snapshots(good)
        def unmerged(path: str) -> object:
            return compare if path.startswith(f"repos/{REPOSITORY}/compare/") else fetch(path)
        self.assertFalse(EVIDENCE.verify_from_api(REPOSITORY, 7, expected_base=BASE, expected_head=HEAD,
            fetch=unmerged, now=NOW, expected_workflow_digest="d" * 64))

    def test_api_failure_is_a_fallback_result(self) -> None:
        self.assertFalse(EVIDENCE.verify_from_api(REPOSITORY, 7, fetch=snapshots(None, api_fail=True)))
