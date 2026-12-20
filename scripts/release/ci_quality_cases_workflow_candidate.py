from __future__ import annotations

from just_source import read_justfile
from ci_quality_cases_evidence_support import WorkflowContractBase


class CandidateProofTests(WorkflowContractBase):
    def test_candidate_build_proof_uses_pinned_performance_runtime(self) -> None:
        justfile = read_justfile(self.ROOT)
        recipe = justfile.split("html-performance-candidate-build-proof output capacity_binding capacity_binding_sha256:\n", 1)[1].split("\n\n", 1)[0].strip()
        self.assertEqual(recipe, "{{HTML_PERFORMANCE_SCIPY_ENV}} python3 scripts/release/run_html_performance.py --bootstrap produce --repo {{quote(REPO_ROOT)}} --output {{quote(output)}} --capacity-binding {{quote(capacity_binding)}} --capacity-binding-sha256 {{quote(capacity_binding_sha256)}} --candidate-build-only")

    def test_local_release_check_keeps_full_quality_gate(self) -> None:
        justfile = read_justfile(self.ROOT)
        self.assertIn("release-check: release-quality release-specific", justfile)
        self.assertIn("release-preflight-check: release-openspec-archive release-verify", justfile)
