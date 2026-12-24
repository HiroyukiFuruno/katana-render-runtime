from __future__ import annotations

from ci_contract_workflow import legacy_ci

from pathlib import Path
import tempfile

from mac_workflow_cases_base import workflow_job, workflow_steps
from mac_workflow_cases_base import CI_PATH, EVIDENCE, MacWorkflowContractBase, eval_step_if


class EvidenceScopeCases(MacWorkflowContractBase):
    def test_mac_quality_steps_exactly_cover_the_evidence_command_map(self) -> None:
        mac_applicable_names = {
            step["name"]
            for step in self.steps
            if step.get("name")
            and any(
                eval_step_if(step.get("if", "true"), "mac-arm64", "macos-latest", outcome, reuse)
                for outcome, reuse in (("failure", "false"), ("success", "true"))
            )
        }
        self.assertEqual(mac_applicable_names, set(EVIDENCE.MAC_WORKFLOW_STEP_COMMANDS))
        mac_quality_names = {
            name
            for name, command_ids in EVIDENCE.MAC_WORKFLOW_STEP_COMMANDS.items()
            if command_ids
        }
        self.assertTrue(mac_quality_names)
        mapped_commands = {
            command_id
            for command_ids in EVIDENCE.MAC_WORKFLOW_STEP_COMMANDS.values()
            for command_id in command_ids
        }
        self.assertEqual(mapped_commands, {command_id for command_id, _ in EVIDENCE.COMMANDS})

    def test_html_evidence_uploads_follow_the_selected_phase(self) -> None:
        archived_steps = workflow_steps(workflow_job(legacy_ci(), "test"))
        final_upload = next(
            step for step in archived_steps
            if step.get("name") == "Upload independent HTML comparison evidence"
        )
        interim_upload = next(
            step for step in archived_steps
            if step.get("name") == "Upload interim HTML comparison evidence"
        )
        for platform, os_name, phase, expected_final, expected_interim in (
            ("linux64", "ubuntu-latest", "final", True, False),
            ("linux64", "ubuntu-latest", "interim", False, True),
            ("mac-arm64", "macos-latest", "final", False, False),
            ("win64", "windows-latest", "interim", False, False),
        ):
            with self.subTest(platform=platform, phase=phase):
                self.assertEqual(
                    eval_step_if(
                        final_upload["if"], platform, os_name, "failure", "false", phase
                    ),
                    expected_final,
                )
                self.assertEqual(
                    eval_step_if(
                        interim_upload["if"], platform, os_name, "failure", "false", phase
                    ),
                    expected_interim,
                )

    def test_unknown_mac_quality_step_disables_evidence_scope_reuse(self) -> None:
        self.assertTrue(EVIDENCE.workflow_scope_supported(CI_PATH))
        injected_step = (
            "      - name: New Mac quality task\n"
            "        if: (matrix.platform != 'mac-arm64' || steps.mac_proof.outcome != 'success' || steps.mac_proof.outputs.reuse != 'true')\n"
            "        run: just new-quality-check\n\n"
        )
        mutated = self.workflow.replace("      - name: Run tests\n", injected_step + "      - name: Run tests\n", 1)
        self.assertNotEqual(mutated, self.workflow)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "workflow.yml"
            path.write_text(mutated, encoding="utf-8")
            self.assertFalse(EVIDENCE.workflow_scope_supported(path))

            extra_command = self.workflow.replace(
                "        run: just unit-test\n",
                "        run: just unit-test && just unreviewed-check\n",
                1,
            )
            self.assertNotEqual(extra_command, self.workflow)
            path.write_text(extra_command, encoding="utf-8")
            self.assertFalse(EVIDENCE.workflow_scope_supported(path))

    def test_proof_step_is_optional_and_report_remains_after_it(self) -> None:
        proof = next(step for step in self.steps if step.get("id") == "mac_proof")
        report = next(step for step in self.steps if step.get("name") == "Report reused local macOS evidence")
        scope = workflow_steps(workflow_job(self.workflow, "validation_scope"))
        verification = next(step for step in scope if step.get("id") == "mac_verify")
        self.assertEqual(verification.get("continue-on-error"), "true")
        self.assertIn("--verify --before-allocation", self.workflow)
        self.assertIn("github.event_name == 'pull_request'", verification["if"])
        self.assertNotIn("continue-on-error", proof)
        self.assertIn("github.event_name == 'pull_request'", proof["if"])
        self.assertIn("--verify", self.workflow)
        self.assertIn("steps.mac_proof.outcome == 'success'", report["if"])
        self.assertIn("steps.mac_proof.outputs.reuse == 'true'", report["if"])

    def test_previous_workflow_hash_cannot_satisfy_the_current_scope(self) -> None:
        previous_hashes = (
            "31dc702d27315a94b788ef892f915540672309df17704ff39051a02de77f4903",
            "90c725cbb7b4340db893396ec34859e5d2d3bef23d53d04de7e54a60024d9981",
            "abb4783fe6442cb41afe87d699eed779c9af840fad4089c409912cd0099ccda6",
            "90af766fe88afe6b31e957248c2e3aa3d66b4c3505d0b7a6ffc6e4d649c35c27",
            "3001411b004161561ddc1ef97bcada596271597df40b58656e3669a010cbb7d1",
            "0910109559adc7c9ee68cc6a7d2001996c732ec70670b2df0a061d354a2d1cc5",
            "3079f7d72844b4d7f5c0bcb6308a552715302b3840b205fb51f19e139da22c50",
            "44d135c35f89f5865af191b12cead8c3f45749272268a12efd1394c3a290b36a",
            "8840314e973333983ccae5b338338dfde0c19c264ac16f4d7662aecf5fbcc795",
            "a632de2fa6c15e435dd820bcdd0eca7f2f8c08d8ec7a5a6ecbd4055d55de8290",
            "ae6a1e690eda17aed4d42a13145c29c1b9869301c2aadeeddbaf60366c4013be",
            "b7226b9b6c7cc4d5b7e4e43d198fd934fff68e165d4f148202f9d1ba86ded672",
            "bfc837380ceca4025bf9f8e4c6fec7e666a74c25c8c242755de949dbc1d0718b",
            "eeb6ee4a7b8941b543715f07596c47f0bee8563d25450ef640176390fbad8502",
            "c3899cef46f58b9478e84f88c21686f5ba0e7488381ed6b7fb7e78ef224bdeb8",
        )
        current_hash = EVIDENCE.workflow_digest(CI_PATH)
        self.assertTrue(EVIDENCE.workflow_scope_supported(CI_PATH))
        self.assertEqual(current_hash, EVIDENCE.SUPPORTED_WORKFLOW_SHA256)
        for previous_hash in previous_hashes:
            with self.subTest(previous_hash=previous_hash):
                self.assertNotEqual(current_hash, previous_hash)
                self.assertNotEqual(EVIDENCE.scope_digest(previous_hash), EVIDENCE.scope_digest(current_hash))
