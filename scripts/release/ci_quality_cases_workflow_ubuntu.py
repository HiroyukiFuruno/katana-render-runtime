from __future__ import annotations

from ci_contract_workflow import expanded_ci, legacy_ci
from ci_quality_cases_evidence_base import MODULE, PINNED_SETUP_UV_STEP
from ci_quality_cases_evidence_support import WorkflowContractBase


class LinuxQualityWorkflowTests(WorkflowContractBase):
    def test_ubuntu_ci_owns_the_quality_steps_and_bounded_coverage(self) -> None:
        workflow = expanded_ci()
        test_job = workflow[workflow.index("  test:\n") : workflow.index("  paired-performance:\n")]
        self.assertIn(
            "- name: Install Python analysis tools\n"
            "        if: matrix.os == 'ubuntu-latest' || (matrix.platform == 'mac-arm64' "
            "&& (steps.mac_proof.outcome != 'success' || steps.mac_proof.outputs.reuse != 'true'))\n"
            f"        {PINNED_SETUP_UV_STEP}",
            test_job,
        )
        contract_start = test_job.index("- name: Run automation contract tests")
        self.assertLess(test_job.index("- name: Install capacity cleanup tool"), contract_start)
        self.assertLess(contract_start, test_job.index("- name: Check Rust types"))
        self.assertIn(
            "run: |\n"
            "          source scripts/release/check-linux-contracts.sh\n"
            "          just check-contracts",
            test_job[contract_start:test_job.index("- name: Check formatting")],
        )
        contract = (self.ROOT / "scripts/release/check-linux-contracts.sh").read_text(encoding="utf-8")
        self.assertLess(contract.index("sha256sum --check"), contract.index("tar -xzf"))
        self.assertIn("--require-hashes scripts/release/html-performance-requirements.lock", contract)
        self.assertIn('export KRR_CONTRACT_RTK_DIRECTORY="$tool_dir"', contract)
        self.assertIn('export PATH="$tool_dir/python/bin:$PATH"', contract)
        source_mode = 'if [[ "${BASH_SOURCE[0]}" != "$0" ]]; then\n  return 0\nfi'
        self.assertIn(source_mode, contract)
        self.assertLess(contract.index('export PATH="$tool_dir/python/bin:$PATH"'), contract.index(source_mode))
        self.assertLess(contract.index(source_mode), contract.index("  just check-contracts\n  exit\n"))
        self.assertIn("  just check-contracts\n  exit\n", contract)
        self.assertIn("for suite in hooks release quality mermaid; do", contract)
        self.assertIn("python3 -m unittest discover -s scripts/validation-timing -p test_measure.py", contract)
        self.assertTrue(contract.rstrip().endswith('exit "$status"'))
        for step in MODULE.REQUIRED_STEPS:
            self.assertIn(f"- name: {step}", workflow)
        coverage = workflow[workflow.index("- name: Run coverage") :]
        self.assertIn("timeout-minutes: 45", coverage)
        self.assertIn("- name: Diagnose coverage failure", coverage)
        self.assertIn("- name: Record immutable PR base evidence", workflow)
        self.assertIn("- name: Upload immutable PR base evidence", workflow)
        self.assertIn("ci-quality-evidence-${{ github.run_id }}-${{ github.run_attempt }}", workflow)
        self.assertIn("github.event.pull_request.base.sha", workflow)
        self.assertIn("run: just html-fidelity-probe-build", test_job)
        self.assertIn(
            '        env: {PR_HEAD_SHA: "${{ github.event.pull_request.head.sha || github.sha }}"}\n'
            '        run: phase="$(python3 scripts/release/html_fidelity_policy.py --format phase)" '
            '&& just html-diagram-consumer-check "$phase" tmp/html-diagram-consumer',
            test_job,
        )
        self.assertNotIn("run: just html-release-fidelity-check", test_job)
        raw = (self.ROOT / ".github/workflows/test-and-build.yml").read_text(encoding="utf-8")
        for name in MODULE.REQUIRED_STEPS:
            self.assertEqual(raw.count(f"      - name: {name}\n"), 1)
        self.check_artifacts(workflow, published=True)

    def test_pre_split_artifacts_and_attestation(self) -> None:
        workflow = legacy_ci()
        self.check_artifacts(workflow, published=False)
        paired_job = workflow[workflow.index("  paired-performance:\n") :]
        self.assertIn("      attestations: write", paired_job)
        self.assertIn("      id-token: write", paired_job)
        upload = self.workflow_step(workflow, "Upload immutable source and run bound paired evidence")
        attest = self.workflow_step(workflow, "Attest immutable paired performance artifact")
        self.assertLess(paired_job.index(upload), paired_job.index(attest))
        self.assertIn("uses: actions/attest@1e69f48acb82d1966a394da916b4c1698aa569d6", attest)
        self.assertIn("subject-name: html-performance-paired-${{ steps.source.outputs.head }}-${{ github.run_id }}-${{ github.run_attempt }}", attest)
        self.assertIn("subject-digest: sha256:${{ steps.paired_performance_upload.outputs.artifact-digest }}", attest)

    def check_artifacts(self, workflow: str, *, published: bool) -> None:
        expected_artifacts = {
            "Upload independent HTML comparison evidence": (
                "name: html-chrome-fidelity",
                "path: tmp/html-chrome-fidelity-suite",
                "if-no-files-found: error",
            ),
            "Upload interim HTML comparison evidence": (
                "name: html-chrome-fidelity-interim-v0.4.24",
                "tmp/html-fidelity/interim",
                "tmp/html-fidelity/dynamic-interim",
                "tmp/html-fidelity/input-state-interim",
                "retention-days: 14",
                "if-no-files-found: error",
            ),
            "Upload release95 HTML comparison evidence": (
                "name: html-chrome-fidelity-release95",
                "tmp/html-fidelity/release95",
                "tmp/html-fidelity/dynamic-release95",
                "tmp/html-fidelity/input-state-release95",
                "retention-days: 14",
                "if-no-files-found: error",
            ),
            "Upload HTML interaction evidence": (
                "name: html-chrome-interactions",
                "path: tmp/html-interaction-suite",
                "if-no-files-found: error",
            ),
            "Upload immutable PR base evidence": (
                "name: ci-quality-evidence-${{ github.run_id }}-${{ github.run_attempt }}",
                "path: ${{ runner.temp }}/ci-quality-evidence.json",
                "retention-days: 7",
                "if-no-files-found: error",
            ),
            "Upload immutable source and run bound paired evidence": (
                "id: paired_performance_upload",
                "name: html-performance-paired-${{ steps.source.outputs.head }}-${{ github.run_id }}-${{ github.run_attempt }}",
                "path: tmp/html-performance-producer/bundle",
                "retention-days: 14",
                "if-no-files-found: error",
            ),
            "Upload failed measurement diagnostics": (
                "name: html-performance-diagnostics-${{ steps.source.outputs.head }}-${{ github.run_id }}-${{ github.run_attempt }}",
                "tmp/html-performance-producer/*/reports/*.json",
                "if: failure()",
                "if-no-files-found: warn",
            ),
        }
        upload_pin = "uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9"
        for name, required_attributes in expected_artifacts.items():
            if published and name != "Upload immutable PR base evidence":
                self.assertNotIn(f"- name: {name}", workflow)
                continue
            with self.subTest(artifact=name):
                block = self.workflow_step(workflow, name)
                self.assertIn(upload_pin, block)
                for attribute in required_attributes:
                    self.assertIn(attribute, block)
