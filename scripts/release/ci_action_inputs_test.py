"""Check the actual caller bindings behind the expanded step contracts."""
from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import tempfile
import unittest

from ci_contract_workflow import ROOT, WORKFLOW, expand_anchors
from html_fidelity_policy import ACTION_PATHS
from macos_workflow_identity import workflow_scope_supported


class WorkflowInputsTest(unittest.TestCase):
    def test_all_actions_are_bound_to_the_original_pull_request_and_moon(self) -> None:
        text = (ROOT / WORKFLOW).read_text(encoding="utf8")
        references = set(re.findall(r"uses: \./(\.github/actions/[^\s]+)", text))
        self.assertEqual({Path(p) / "action.yml" for p in references}, set(ACTION_PATHS))
        inputs = json.loads((ROOT / "scripts/html/moon-authority-inputs.json").read_bytes())["inputs"]
        self.assertTrue(inputs[WORKFLOW])
        self.assertEqual({Path(p) for p in inputs if p.startswith(".github/actions/")}, set(ACTION_PATHS))
        for path in ACTION_PATHS:
            self.assertNotIn("uses: ./", (ROOT / path).read_text(encoding="utf8"))

    def test_any_mutated_or_missing_action_invalidates_local_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            for path in (Path(WORKFLOW), *ACTION_PATHS):
                destination = directory / path
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / path, destination)
            workflow = directory / WORKFLOW
            self.assertTrue(workflow_scope_supported(workflow))
            for path in (Path(WORKFLOW), *ACTION_PATHS):
                with self.subTest(path=path):
                    target = directory / path
                    target.write_bytes(target.read_bytes() + b"\n")
                    self.assertFalse(workflow_scope_supported(workflow))
                    target.unlink()
                    self.assertFalse(workflow_scope_supported(workflow))
                    shutil.copyfile(ROOT / path, target)
                    self.assertTrue(workflow_scope_supported(workflow))

    def test_binding_transfers_both_verifier_outputs_to_the_same_matrix_entry(self) -> None:
        workflow = expand_anchors((ROOT / WORKFLOW).read_text(encoding="utf8"))
        tools = (ROOT / ".github/actions/native-tools/action.yml").read_text(encoding="utf8")
        self.assertIn("value: ${{ steps.mac_proof.outcome }}", tools)
        self.assertIn("value: ${{ steps.mac_proof.outputs.reuse }}", tools)
        matrix = (
            "        with:\n"
            "          os: ${{ matrix.os }}\n"
            "          platform: ${{ matrix.platform }}\n"
        )
        self.assertIn("      - uses: ./.github/actions/native-tools\n        id: tools\n" + matrix, workflow)
        for name in ("native-checks", "runtime-assets"):
            self.assertIn(
                f"      - uses: ./.github/actions/{name}\n" + matrix +
                "          outcome: ${{ steps.tools.outputs.outcome }}\n"
                "          reuse: ${{ steps.tools.outputs.reuse }}\n",
                workflow,
            )

    def test_diagnostics_remain_available_but_failed_jobs_do_not_publish_success(self) -> None:
        workflow = (ROOT / WORKFLOW).read_text(encoding="utf8")
        self.assertIn(
            "      - uses: ./.github/actions/quality-evidence\n"
            "        if: matrix.os == 'ubuntu-latest' && always()\n"
            "        with:\n          result: ${{ job.status }}\n", workflow,
        )
        action = (ROOT / ".github/actions/quality-evidence/action.yml").read_text(encoding="utf8")
        self.assertIn("if: always() && inputs.result != 'success'", action)
        guard = "if: github.event_name == 'pull_request' && inputs.result == 'success' && success()"
        self.assertEqual(action.count(guard), 2)
