from __future__ import annotations

from html_performance_memory_policy import CURRENT_ACCEPTANCE_POLICY_VERSION
from unittest.mock import patch
import importlib.metadata
import local_html_performance_evidence as proof
import local_macos_evidence as mac
import platform
import verify_html_performance_evidence as gate

from local_html_proof_fixture import LocalHtmlProofCase


class HtmlProofCollectionTests(LocalHtmlProofCase):
    def test_collector_never_accepts_failed_formal_verification(self) -> None:
        from contextlib import ExitStack
        from pathlib import Path
        with ExitStack() as stack:
            for platform_target, platform_value in (("system", "Darwin"), ("machine", "arm64")):
                stack.enter_context(patch.object(platform, platform_target, return_value=platform_value))
            for mac_target, mac_value in (("macos_product_version", "15.0"),
                                  ("require_standard_index_flags", None), ("git_status", ""),
                                  ("workflow_scope_supported", True), ("head_worktree_bytes_digest", "source"),
                                  ("workflow_digest", self.workflow), ("gh_token", "token"),
                                  ("canonical_owner", "owner"), ("validate_pr", ("b" * 40, "c" * 40))):
                stack.enter_context(patch.object(mac, mac_target, return_value=mac_value))
            stack.enter_context(patch.object(mac, "run_git", side_effect=lambda *args:
                                            "b" * 40 if args[0] == "merge-base" else "c" * 40))
            api = stack.enter_context(patch.object(mac, "api_request", return_value={"login": "owner"}))
            stack.enter_context(patch.object(gate, "sha256", return_value="d" * 64))
            stack.enter_context(patch.object(proof, "installed_identity", return_value="f" * 64))
            verifier = stack.enter_context(patch.object(gate, "verify", side_effect=ValueError("failed")))
            with self.assertRaisesRegex(ValueError, "failed"):
                proof.collect("owner/repo", 3, Path("/unused"))
            verifier.assert_called_once_with(Path("/unused"), mac.ROOT,
                                              memory_policy_version=CURRENT_ACCEPTANCE_POLICY_VERSION)
            self.assertTrue(all(call.args[1] != "POST" for call in api.call_args_list))

    def test_collector_requires_current_memory_policy_for_fresh_and_rejects_legacy_results(self) -> None:
        from contextlib import ExitStack
        from pathlib import Path
        formal: dict[str, object] = {
            "head": "c" * 40, "conditions": 84, "candidateConditions": 84,
            "checks": 1680, "memoryPolicyVersion": CURRENT_ACCEPTANCE_POLICY_VERSION,
            "retainedMemoryConditions": 84, "memoryPolicyAssessments": [{}] * 84,
        }
        with ExitStack() as stack:
            for name, value in (("system", "Darwin"), ("machine", "arm64"), ("platform", "host")):
                stack.enter_context(patch.object(platform, name, return_value=value))
            mac_patches: tuple[tuple[str, object], ...] = (
                ("macos_product_version", "27.2"),
                ("require_standard_index_flags", None), ("git_status", ""),
                ("workflow_scope_supported", True),
                ("head_worktree_bytes_digest", "source"),
                ("workflow_digest", self.workflow), ("gh_token", "token"),
                ("canonical_owner", "owner"), ("validate_pr", ("b" * 40, "c" * 40)),
                ("base_is_merged", True), ("utc_now", "2027-01-01T00:00:00Z"),
            )
            for patch_name, patch_return_value in mac_patches:
                stack.enter_context(patch.object(mac, patch_name, return_value=patch_return_value))
            stack.enter_context(patch.object(mac, "run_git", side_effect=lambda *args:
                                            "b" * 40 if args[0] == "merge-base" else "c" * 40))
            stack.enter_context(patch.object(mac, "api_request", return_value={"login": "owner"}))
            stack.enter_context(patch.object(gate, "sha256", return_value="d" * 64))
            stack.enter_context(patch.object(proof, "installed_identity", return_value="f" * 64))
            stack.enter_context(patch.object(proof, "require_measurement_host"))
            stack.enter_context(patch.object(importlib.metadata, "version", return_value="1.18.1"))
            verify = stack.enter_context(patch.object(gate, "verify", return_value=formal))
            require_current = stack.enter_context(patch.object(
                gate, "_require_cli_current_memory", wraps=gate._require_cli_current_memory))
            proof.collect("owner/repo", 3, Path("/unused"))
            verify.assert_called_once_with(Path("/unused"), mac.ROOT,
                                           memory_policy_version=CURRENT_ACCEPTANCE_POLICY_VERSION)
            require_current.assert_called_once_with(formal, reused=False)

        with self.assertRaisesRegex(ValueError, "retained memory"):
            gate._require_cli_current_memory({}, reused=False)
        legacy: gate.JsonObject = {
            "memoryPolicyVersion": "html-memory-v6", "retainedMemoryConditions": 84,
            "memoryPolicyAssessments": [{}] * 84,
        }
        with self.assertRaisesRegex(ValueError, "retained memory"):
            gate._require_cli_current_memory(legacy, reused=False)
