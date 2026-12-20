from __future__ import annotations

from unittest.mock import patch
import copy
import json
import local_html_performance_evidence as proof
import local_macos_evidence as mac
import unittest
import verify_html_performance_evidence as gate

from local_html_proof_fixture import LocalHtmlProofCase


class HtmlProofIdentityTests(LocalHtmlProofCase):
    def test_requires_exact_identity_and_formal_scope(self) -> None:
        self.assertTrue(self.accepted(self.comment))
        for key, bad in (("head_sha", "f" * 40), ("base_sha", "f" * 40),
                         ("conditions", 83), ("candidate_conditions", 83),
                         ("checks", 1), ("formal_pass", False), ("scope_sha256", "0" * 64), ("os_version", "invalid"),
                         ("memory_policy_version", "html-memory-v6"),
                         ("tools", {"python": "3", "scipy": "wrong", "runtime_sha256": "f" * 64})):
            payload = {**self.payload, key: bad}
            comment = {**self.comment, "body": proof.MARKER + "\n" + json.dumps(payload)}
            self.assertFalse(self.accepted(comment), key)
        changed = copy.deepcopy(self.comment)
        changed["updated_at"] = "2020-01-01T00:00:00Z"
        self.assertFalse(self.accepted(changed))
        changed = copy.deepcopy(self.comment)
        changed["user"] = {"login": "other"}
        self.assertFalse(self.accepted(changed))
        self.now += mac.FRESHNESS_SECONDS + 1
        self.assertFalse(self.accepted(self.comment))

    def test_os_version_and_measurement_host(self) -> None:
        from pathlib import Path
        self.assertTrue(proof.valid_macos_version("27.2"))
        self.assertTrue(proof.valid_macos_version("11.0"))
        self.assertTrue(proof.valid_macos_version("10.15"))
        self.assertFalse(proof.valid_macos_version("27.2-extra"))
        bundle = unittest.mock.Mock()
        bundle.manifest = {"attempts": [{"expected": "expected", "pairManifest": "manifest"}] * 84}
        bundle.json.side_effect = lambda pin: ({"endpointRefs": {"before": "before"}} if pin == "expected" else
                                               {"toolContext": {"platform": "host"}} if pin == "before" else
                                               {"platform": "host"})
        with patch.object(gate, "Bundle", return_value=bundle):
            proof.require_measurement_host(Path("/unused"), "host")
            with self.assertRaisesRegex(ValueError, "platform differs"):
                proof.require_measurement_host(Path("/unused"), "other")

    def test_ci_accepts_local_version_at_most_one_major_ahead(self) -> None:
        for host, accepted in (("26.4", True), ("27.0.1", True), ("25.5", False),
                               ("28.0", False), ("unknown", False)):
            with self.subTest(host=host):
                self.assertEqual(proof.valid(self.comment, "owner/repo", 3, "b" * 40,
                                            "c" * 40, self.workflow, "owner", self.now,
                                            hosted_macos=host), accepted)
