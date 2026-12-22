from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

import macos_host
from ci_contract_workflow import ROOT, WORKFLOW
from mac_fixture_api import EVIDENCE, comment_body
from mac_fixture_base import EvidenceCase
from mac_fixture_metadata import BASE, HEAD, NOW, REPOSITORY
from mac_fixture_receipt import snapshots, valid_comment


class PreallocationTest(EvidenceCase):
    def test_verifier_runs_before_the_native_matrix(self) -> None:
        workflow = (ROOT / WORKFLOW).read_text(encoding="utf-8")
        scope = (ROOT / ".github/actions/validation-scope/action.yml").read_text(encoding="utf-8")
        self.assertIn("mac_reuse: ${{ steps.classify.outputs.mac_reuse }}", workflow)
        self.assertIn("mac_reuse: ${{ needs.validation_scope.outputs.mac_reuse }}", workflow)
        self.assertIn("steps.mac_verify.outcome == 'success' && steps.mac_verify.outputs.reuse == 'true'", scope)
        self.assertIn("--verify --before-allocation", scope)
        self.assertIn('''--base "${{ github.event.pull_request.base.sha }}"''', scope)
        self.assertIn('''--head "${{ github.event.pull_request.head.sha }}"''', scope)
        self.assertIn("github.event.pull_request.head.repo.full_name == github.repository", scope)
        self.assertIn(
            "runs-on: ${{ matrix.platform == 'mac-arm64' && needs.validation_scope.outputs.mac_reuse == 'true'"
            " && 'ubuntu-latest' || matrix.os }}", workflow,
        )

    def test_linux_never_queries_the_host_macos_version_and_defaults_to_no_reuse(self) -> None:
        for valid in (True, False, None):
            with self.subTest(valid=valid), tempfile.TemporaryDirectory() as td:
                file = Path(td) / "output"
                argv = ["evidence", "--verify", "--before-allocation", "--repo", REPOSITORY, "--pr", "7",
                        "--base", BASE, "--head", HEAD, "--output", str(file)]
                error = RuntimeError("service unavailable") if valid is None else None
                with patch.object(sys, "argv", argv), patch.object(macos_host, "macos_product_version") as local, \
                        patch.object(EVIDENCE, "verify_from_api", return_value=valid, side_effect=error) as call:
                    self.assertEqual(EVIDENCE.main(), 0)
                    local.assert_not_called()
                    call.assert_called_once()
                    self.assertIsNone(call.call_args.kwargs["runner_macos_version"])
                result = file.read_text().splitlines()
                self.assertEqual(result, ["reuse=false", "reuse=true"] if valid else ["reuse=false"])

    def test_missing_browser_result_or_mutated_browser_binary_path_forces_hosted_checks(self) -> None:
        for name in ("macos-browser", "chrome", "magick", "node"):
            comment = valid_comment()
            payload = json.loads(comment_body(comment).split("\n", 1)[1])
            if name == "macos-browser":
                before = len(payload["commands"])
                payload["commands"] = [x for x in payload["commands"] if x["id"] != name]
                self.assertEqual(len(payload["commands"]), before - 1)
            else:
                tools = payload["tools"]
                command = json.loads(tools["command_binding"])
                command["executables"][name][0] = "/tmp/" + name
                tools["command_binding"] = json.dumps(command)
            comment["body"] = EVIDENCE.MARKER + "\n" + json.dumps(payload)
            with self.subTest(name=name):
                self.assertFalse(EVIDENCE.verify_from_api(
                    REPOSITORY, 7, expected_base=BASE, expected_head=HEAD,
                    fetch=snapshots(comment), now=NOW, expected_workflow_digest="d" * 64,
                ))
