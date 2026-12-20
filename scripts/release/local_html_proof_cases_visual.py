from __future__ import annotations

from pathlib import Path
from unittest.mock import patch
import json
import local_html_performance_evidence as proof
import local_macos_evidence as mac
import platform
import subprocess
import tempfile
import time
import verify_html_performance_evidence as gate

from local_html_proof_fixture import LocalHtmlProofCase


class HtmlProofVisualTests(LocalHtmlProofCase):
    def visual_payload(self, verification_kind: str) -> dict[str, object]:
        return {"schema": proof.SCHEMA, "repository": "owner/repo", "pull_request": 3,
                "base_sha": "b" * 40, "head_sha": "c" * 40, "workflow_sha256": self.workflow,
                "scope_sha256": proof.visual_scope(self.workflow, verification_kind),
                "completed_at": self.comment["created_at"], "command": proof.VISUAL_COMMAND,
                "verification_kind": verification_kind, "platform": "macos-arm64",
                "os_version": "27.2.1", "capture_manifest_sha256": "d" * 64,
                "plan_sha256": "e" * 64, "source_digest": "f" * 64, "result_sha256": "1" * 64,
                "accepted_conditions": 84, "threshold": 90, "font_identity_equivalence": "established"}

    def test_visual_proof_is_v024_owner_exact_and_27_to_26_only(self) -> None:
        visual = self.visual_payload(proof.VISUAL_KIND)
        comment = {**self.comment, "body": proof.MARKER + "\n" + json.dumps(visual)}
        self.assertTrue(proof.valid(comment, "owner/repo", 3, "b" * 40, "c" * 40,
                                    self.workflow, "owner", self.now, hosted_macos="26.4"))
        self.assertTrue(proof.valid(comment, "owner/repo", 3, "b" * 40, "c" * 40,
                                    self.workflow, "owner", self.now))
        for host in ("27.1", "25.9", "26.invalid"):
            self.assertFalse(proof.valid(comment, "owner/repo", 3, "b" * 40, "c" * 40,
                                         self.workflow, "owner", self.now, hosted_macos=host))
        visual["verification_kind"] = "other"
        self.assertFalse(proof.valid({**comment, "body": proof.MARKER + "\n" + json.dumps(visual)},
                                     "owner/repo", 3, "b" * 40, "c" * 40, self.workflow, "owner", self.now,
                                     hosted_macos="26.4"))

    def test_v025_visual_proof_is_distinct_and_requires_deferred_policy(self) -> None:
        with patch.object(
            subprocess,
            "run",
            return_value=subprocess.CompletedProcess(["bash"], 0, "deferred-to-issue-106\n", ""),
        ) as run:
            self.assertEqual(proof.visual_kind_for_version("0.4.25"), proof.DEFERRED_VISUAL_KIND)
            run.assert_called_once()
        with patch.object(
            subprocess,
            "run",
            return_value=subprocess.CompletedProcess(["bash"], 0, "required\n", ""),
        ):
            with self.assertRaisesRegex(mac.EvidenceError, "deferred HTML performance policy"):
                proof.visual_kind_for_version("0.4.25")
        self.assertNotEqual(proof.visual_scope(self.workflow),
                            proof.visual_scope(self.workflow, proof.DEFERRED_VISUAL_KIND))

    def test_v025_visual_proof_accepts_only_its_distinct_kind_and_scope(self) -> None:
        visual = self.visual_payload(proof.DEFERRED_VISUAL_KIND)
        comment = {**self.comment, "body": proof.MARKER + "\n" + json.dumps(visual)}
        self.assertTrue(proof.valid(comment, "owner/repo", 3, "b" * 40, "c" * 40,
                                    self.workflow, "owner", self.now, hosted_macos="26.4"))
        visual["scope_sha256"] = proof.visual_scope(self.workflow)
        self.assertFalse(proof.valid({**comment, "body": proof.MARKER + "\n" + json.dumps(visual)},
                                     "owner/repo", 3, "b" * 40, "c" * 40,
                                     self.workflow, "owner", self.now, hosted_macos="26.4"))

    def test_v026_visual_requires_deferred_policy_and_distinct_scope(self) -> None:
        with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess(
                ["bash"], 0, "deferred-to-issue-106\n", "")) as run:
            self.assertEqual(proof.visual_kind_for_version("0.4.26"), proof.V026_VISUAL_KIND)
            self.assertEqual(run.call_args.args[0][-1], "0.4.26")
        for mode in ("required", "unknown", ""):
            with self.subTest(mode=mode), patch.object(subprocess, "run", return_value=subprocess.CompletedProcess(
                    ["bash"], 0, mode, "")):
                with self.assertRaisesRegex(mac.EvidenceError, "deferred HTML performance policy"):
                    proof.visual_kind_for_version("0.4.26")
        scopes = {proof.visual_scope(self.workflow, kind) for kind in proof.VISUAL_KINDS}
        self.assertEqual(len(scopes), 3)
        with self.assertRaises(mac.EvidenceError):
            proof.visual_kind_for_version("0.4.27")

    def test_v026_visual_api_never_satisfies_performance_or_other_version(self) -> None:
        visual = self.visual_payload(proof.V026_VISUAL_KIND)
        comment = {**self.comment, "body": proof.MARKER + "\n" + json.dumps(visual)}
        with (patch.object(mac, "workflow_scope_supported", return_value=True),
              patch.object(mac, "gh_token", return_value="token"),
              patch.object(mac, "api_request", return_value={}),
              patch.object(mac, "canonical_owner", return_value="owner"),
              patch.object(mac, "validate_pr", return_value=("b" * 40, "c" * 40)),
              patch.object(mac, "base_is_merged", return_value=True),
              patch.object(mac, "workflow_digest", return_value=self.workflow),
              patch.object(mac, "read_comments_api", return_value=[comment]),
              patch.object(time, "time", return_value=self.now),
              patch.object(proof, "workspace_version", return_value="0.4.26"),
              patch.object(subprocess, "run", return_value=subprocess.CompletedProcess(
                  ["bash"], 0, "deferred-to-issue-106\n", "")) as mode):
            args = ("owner/repo", 3, "b" * 40, "c" * 40)
            self.assertTrue(proof.verify_from_api(*args, visual=True))
            self.assertFalse(proof.verify_from_api(*args))
            mode.return_value = subprocess.CompletedProcess(["bash"], 0, "required\n", "")
            self.assertFalse(proof.verify_from_api(*args, visual=True))
            mode.return_value = subprocess.CompletedProcess(["bash"], 0, "deferred-to-issue-106\n", "")
            with patch.object(proof, "workspace_version", return_value="0.4.25"):
                self.assertFalse(proof.verify_from_api(*args, visual=True))
            for key, bad in (("base_sha", "0" * 40), ("head_sha", "0" * 40),
                             ("workflow_sha256", "0" * 64), ("source_digest", "invalid"),
                             ("scope_sha256", proof.visual_scope(self.workflow, proof.DEFERRED_VISUAL_KIND))):
                altered = {**visual, key: bad}
                comment["body"] = proof.MARKER + "\n" + json.dumps(altered)
                self.assertFalse(proof.verify_from_api(*args, visual=True), key)
            comment["body"] = proof.MARKER + "\n" + json.dumps(visual)
            comment["user"] = {"login": "other"}
            self.assertFalse(proof.verify_from_api(*args, visual=True))

    def test_visual_collector_requires_validated_source_and_fixed_observer(self) -> None:
        source = "a" * 64
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest, plan, receipt = (root / name for name in ("captures.json", "plan.json", "receipt.json"))
            plan.write_text("{}", encoding="utf8")
            context = {"sourceManifest": {"digest": source},
                       "os": {"release": platform.release(), "version": platform.version()}}
            receipt.write_text(json.dumps({"browserExecutableSha256": proof.VISUAL_OBSERVER_SHA256}),
                               encoding="utf8")
            condition = {"chromeReceiptPath": str(receipt), "chromeReceiptSha256": gate.sha256(receipt)}
            manifest.write_text(json.dumps({"producerContext": context, "producerContextAfter": context,
                                           "conditions": [condition] * 84}),
                                encoding="utf8")
            validated = {"schema": "krr-html84-independent-stage90-validation-v1",
                         "acceptance": True, "threshold": 90, "fontIdentityEquivalence": "established",
                         "conditions": [{}] * 84, "manifestSha256": gate.sha256(manifest),
                         "planSha256": gate.sha256(plan)}
            completed = subprocess.CompletedProcess(["bun"], 0, json.dumps(validated))
            with (patch.object(proof, "_current_source_digest", return_value=source) as current_source,
                  patch.object(subprocess, "run", return_value=completed) as check):
                self.assertEqual(proof.validate_visual(manifest, plan)["accepted_conditions"], 84)
                self.assertIn(proof.VISUAL_COMMAND, check.call_args.args[0])
                plan.write_text('{"changed":true}', encoding="utf8")
                with self.assertRaisesRegex(mac.EvidenceError, "did not establish"):
                    proof.validate_visual(manifest, plan)
                receipt.write_text("{}", encoding="utf8")
                with self.assertRaisesRegex(mac.EvidenceError, "receipt SHA differs"):
                    proof.validate_visual(manifest, plan)
                condition["chromeReceiptSha256"] = gate.sha256(receipt)
                manifest.write_text(json.dumps({"producerContext": context, "producerContextAfter": context,
                                                "conditions": [condition] * 84}),
                                    encoding="utf8")
                with self.assertRaisesRegex(mac.EvidenceError, "observer differs"):
                    proof.validate_visual(manifest, plan)
                current_source.return_value = "b" * 64
                with self.assertRaisesRegex(mac.EvidenceError, "source differs"):
                    proof.validate_visual(manifest, plan)
