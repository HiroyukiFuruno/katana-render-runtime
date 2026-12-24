from __future__ import annotations

from pathlib import Path
from unittest.mock import patch
import copy
import json
import tempfile

from mac_fixture_api import EVIDENCE, comment_body
from mac_fixture_base import EvidenceCase
from mac_fixture_bun import BUN_ARCHIVE, BUN_RELEASE, FixtureDownloadResponse
from mac_fixture_metadata import BASE, HEAD, NOW, REPOSITORY
from mac_fixture_receipt import snapshots, valid_comment


class ReceiptEvidenceTest(EvidenceCase):
    def test_fresh_bun_release_metadata_and_archive_fail_closed_to_hosted_ci(self) -> None:
        good = valid_comment()
        bad_release = copy.deepcopy(BUN_RELEASE)
        bad_release["tag_name"] = "bun-v1.4.1"
        with self.subTest(reason="release metadata mismatch"):
            self.assertFalse(EVIDENCE.verify_from_api(
                REPOSITORY, 7, expected_base=BASE, expected_head=HEAD,
                fetch=snapshots(good, bun_release=bad_release), now=NOW,
                expected_workflow_digest="d" * 64,
            ))
        with self.subTest(reason="release API unavailable"):
            self.assertFalse(EVIDENCE.verify_from_api(
                REPOSITORY, 7, expected_base=BASE, expected_head=HEAD,
                fetch=snapshots(good, bun_api_fail=True), now=NOW,
                expected_workflow_digest="d" * 64,
            ))
        with self.subTest(reason="archive download unavailable"), patch.object(
            EVIDENCE.request, "urlopen", side_effect=EVIDENCE.error.URLError("offline"),
        ):
            self.assertFalse(EVIDENCE.verify_from_api(
                REPOSITORY, 7, expected_base=BASE, expected_head=HEAD,
                fetch=snapshots(good), now=NOW, expected_workflow_digest="d" * 64,
            ))
        with self.subTest(reason="downloaded archive bytes mismatch"), patch.object(
            EVIDENCE.request, "urlopen", return_value=FixtureDownloadResponse(BUN_ARCHIVE + b"tampered"),
        ):
            self.assertFalse(EVIDENCE.verify_from_api(
                REPOSITORY, 7, expected_base=BASE, expected_head=HEAD,
                fetch=snapshots(good), now=NOW, expected_workflow_digest="d" * 64,
            ))

    def test_bunx_requires_the_exact_bun_path_and_digest(self) -> None:
        tools = json.loads(comment_body(valid_comment()).split("\n", 1)[1])["tools"]
        EVIDENCE.validate_pinned_tools(tools)
        for change in ("absent", "path", "digest"):
            command = json.loads(tools["command_binding"])
            entries = command["executables"]
            if change == "absent":
                del entries["bunx"]
            elif change == "path":
                entries["bunx"][0] = "/other/bun"
            else:
                entries["bunx"][1] = "f" * 64
            with self.subTest(change=change), self.assertRaises(EVIDENCE.EvidenceError):
                EVIDENCE.validate_pinned_tools({**tools, "command_binding": json.dumps(command)})

    def test_analysis_tools_require_exact_paths_and_digests(self) -> None:
        tools = json.loads(comment_body(valid_comment()).split("\n", 1)[1])["tools"]
        EVIDENCE.validate_pinned_tools(tools)
        for name in ("uv", "uvx", "shellcheck"):
            for change in ("absent", "path", "digest"):
                command = json.loads(tools["command_binding"])
                entries = command["executables"]
                if change == "absent":
                    del entries[name]
                elif change == "path":
                    entries[name][0] = "/other/" + name
                else:
                    entries[name][1] = "f" * 64
                with self.subTest(name=name, change=change), self.assertRaises(EVIDENCE.EvidenceError):
                    EVIDENCE.validate_pinned_tools({**tools, "command_binding": json.dumps(command)})

    def test_receipt_bun_hash_must_match_fresh_official_archive_bytes(self) -> None:
        good = valid_comment()
        payload = json.loads(comment_body(good).split("\n", 1)[1])
        command = json.loads(payload["tools"]["command_binding"])
        for name in ("bun", "bunx"):
            command["executables"][name][1] = "f" * 64
        tools = {
            **payload["tools"], "bun_binary_sha256": "f" * 64,
            "command_binding": json.dumps(command),
        }
        changed = {**good, "body": EVIDENCE.MARKER + "\n" + json.dumps({**payload, "tools": tools})}
        self.assertFalse(EVIDENCE.verify_from_api(
            REPOSITORY, 7, expected_base=BASE, expected_head=HEAD,
            fetch=snapshots(changed), now=NOW, expected_workflow_digest="d" * 64,
        ))

    def test_receipt_rust_tree_and_executable_hashes_must_match_fresh_official_archives(self) -> None:
        original = valid_comment()
        payload = json.loads(comment_body(original).split("\n", 1)[1])
        for target in ("rust_components", "rustc"):
            command = json.loads(payload["tools"]["command_binding"])
            if target == "rust_components":
                command["rust_components"]["rustc"] = "f" * 64
            else:
                command["executables"]["rustc"][1] = "f" * 64
            tools = {**payload["tools"], "command_binding": json.dumps(command)}
            changed = {**original, "body": EVIDENCE.MARKER + "\n" + json.dumps({**payload, "tools": tools})}
            with self.subTest(target=target):
                self.assertFalse(EVIDENCE.verify_from_api(
                    REPOSITORY, 7, expected_base=BASE, expected_head=HEAD,
                    fetch=snapshots(changed), now=NOW, expected_workflow_digest="d" * 64,
                ))

    def test_reads_all_comment_pages_and_rejects_mutation_between_reads(self) -> None:
        good = valid_comment()
        pages: dict[str, int] = {}

        def paginated(path: str) -> object:
            if "comments?" not in path:
                return snapshots(good)(path)
            pages[path] = pages.get(path, 0) + 1
            if path.endswith("page=1"):
                return [{"id": n} for n in range(100)]
            return [good]

        # The hundred non-marker comments are valid filler and are byte-identical on both snapshots.
        self.assertTrue(EVIDENCE.verify_from_api(
            REPOSITORY, 7, expected_base=BASE, expected_head=HEAD,
            fetch=paginated, now=NOW, expected_workflow_digest="d" * 64,
        ))
        self.assertEqual(pages.get(f"repos/{REPOSITORY}/issues/7/comments?per_page=100&page=2"), 2)

        edited_once = {**good}
        comment_reads = 0
        def edited_comments(path: str) -> object:
            if "comments?" not in path:
                return snapshots(good)(path)
            if path.endswith("page=1"):
                return [{"id": n} for n in range(100)]
            nonlocal comment_reads
            comment_reads += 1
            if comment_reads == 2:
                edited_once["updated_at"] = "2027-01-15T08:01:00Z"
            return [copy.deepcopy(edited_once)]
        self.assertFalse(EVIDENCE.verify_from_api(
            REPOSITORY, 7, expected_base=BASE, expected_head=HEAD,
            fetch=edited_comments, now=NOW, expected_workflow_digest="d" * 64,
        ))

    def test_old_head_proof_does_not_block_a_new_current_head_proof(self) -> None:
        good = valid_comment()
        old_payload = json.loads(comment_body(good).split("\n", 1)[1])
        old_payload["head_sha"] = "f" * 40
        old = {**good, "id": 40, "body": EVIDENCE.MARKER + "\n" + json.dumps(old_payload)}
        self.assertTrue(EVIDENCE.verify_from_api(
            REPOSITORY, 7, expected_base=BASE, expected_head=HEAD,
            fetch=snapshots([old, good]), now=NOW, expected_workflow_digest="d" * 64,
        ))

    def test_expired_same_head_proof_can_be_replaced_by_fresh_proof(self) -> None:
        good = valid_comment()
        expired_payload = json.loads(comment_body(good).split("\n", 1)[1])
        expired_payload["completed_at"] = "2027-01-14T07:00:00Z"
        expired = {
            **good, "id": 40, "created_at": expired_payload["completed_at"],
            "updated_at": expired_payload["completed_at"],
            "body": EVIDENCE.MARKER + "\n" + json.dumps(expired_payload),
        }
        self.assertTrue(EVIDENCE.verify_from_api(
            REPOSITORY, 7, expected_base=BASE, expected_head=HEAD,
            fetch=snapshots([expired, good]), now=NOW, expected_workflow_digest="d" * 64,
        ))

    def test_verify_cli_writes_false_then_only_successful_proof_writes_true(self) -> None:
        # The startup false is intentionally preserved if validation raises or the process is interrupted.
        with tempfile.NamedTemporaryFile(mode="r+", encoding="utf-8") as output:
            EVIDENCE.output_reuse(False, output.name)
            self.assertEqual(Path(output.name).read_text(), "reuse=false\n")
