from __future__ import annotations

import unittest
from pathlib import Path

from local_macos_workflow_contract_test import workflow_job, workflow_steps


WORKFLOW = Path(__file__).resolve().parents[2] / ".github/workflows/os-limited-fix.yml"


class OsLimitedFixWorkflowTest(unittest.TestCase):
    def test_dispatch_is_restricted_to_verify_and_exact_candidate(self) -> None:
        source = WORKFLOW.read_text(encoding="utf8")
        self.assertIn("name: OS limited fix\n", source)
        self.assertIn("on:\n  workflow_dispatch:\n", source)
        self.assertNotIn("  pull_request:", source)
        self.assertNotIn("  push:", source)
        job = workflow_job(source, "target")
        self.assertIn("if: github.ref == 'refs/heads/release/verify'", job)
        self.assertIn("ref: ${{ inputs.head_sha }}", job)
        self.assertIn("fetch-depth: 0", job)
        self.assertIn('[[ "$BASE_SHA" =~ ^[0-9a-f]{40}$ ]]', job)
        self.assertIn('[[ "$HEAD_SHA" =~ ^[0-9a-f]{40}$ ]]', job)
        self.assertIn('test "$(git rev-parse HEAD)" = "$HEAD_SHA"', job)
        self.assertIn('git merge-base --is-ancestor "$BASE_SHA" "$HEAD_SHA"', job)

    def test_target_os_and_receipt_are_bound_to_the_run(self) -> None:
        source = WORKFLOW.read_text(encoding="utf8")
        self.assertIn("options: [linux, macos, windows]", source)
        for name in ("rust_cases", "bun_tests", "python_cases"):
            self.assertIn(f"      {name}:\n", source)
        job = workflow_job(source, "target")
        steps = {step.get("name"): step for step in workflow_steps(job)}
        verify = steps["Verify selected cases and changed-line coverage"]
        self.assertEqual(verify.get("id"), "verify")
        self.assertIn('os_limited_fix_check.py --base "$BASE_SHA" --head "$HEAD_SHA" --target',
                      str(verify.get("run")))
        for variable in ("KRR_OS_FIX_RUST_CASES", "KRR_OS_FIX_BUN_TESTS", "KRR_OS_FIX_PYTHON_CASES"):
            self.assertIn(variable, job)
        self.assertIn("Preserve target verification receipt", steps)
        self.assertIn("os-limited-fix-${{ inputs.head_sha }}", job)
        self.assertIn("${{ steps.verify.outputs.receipt }}", job)
        self.assertIn("if-no-files-found: error", job)


if __name__ == "__main__":
    unittest.main()
