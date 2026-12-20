from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
import local_review
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch
from local_review_contract import CHECKS, receipt_payload, validate_receipt
from local_review_lock import review_lock
from local_review_state import ReviewError, command, digest
from local_review_cases_support import TEST_REVIEWED_HEAD_SHA, inputs, review


class CommandEnvironmentTest(unittest.TestCase):
    def test_ci_and_recursion_do_not_start_codex(self) -> None:
        args = Namespace()
        for flag in ("CI", "GITHUB_ACTIONS"):
            with patch.dict(os.environ, {flag: "true"}, clear=True), patch.object(local_review, "invoke_review") as run:
                self.assertEqual(local_review.run(args), 0)
                run.assert_not_called()
        with patch.dict(os.environ, {"KRR_LOCAL_REVIEW_ACTIVE": "1"}, clear=True):
            with self.assertRaisesRegex(ReviewError, "nested"):
                local_review.run(args)

    def test_command_uses_rtk_locally_and_raw_tool_in_ci_when_rtk_is_absent(self) -> None:
        completed = subprocess.CompletedProcess(["git"], 0, stdout="ok\n", stderr="")
        with patch("local_review_state.shutil.which", return_value="/bin/rtk"), patch("local_review_state.subprocess.run", return_value=completed) as run:
            with patch.dict(os.environ, {}, clear=True):
                self.assertEqual(command(["git", "status"], Path.cwd()), "ok\n")
            self.assertEqual(run.call_args.args[0], ["/bin/rtk", "proxy", "git", "--no-replace-objects", "status"])
        with patch("local_review_state.shutil.which", return_value=None), patch("local_review_state.subprocess.run", return_value=completed) as run:
            with patch.dict(os.environ, {"CI": "true"}, clear=True):
                self.assertEqual(command(["git", "status"], Path.cwd()), "ok\n")
            self.assertEqual(run.call_args.args[0], ["git", "--no-replace-objects", "status"])
        with patch("local_review_state.shutil.which", return_value=None), patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(ReviewError, "rtk is required"):
                command(["git", "status"], Path.cwd())
        for flag in ("CI", "GITHUB_ACTIONS"):
            with patch("local_review_state.shutil.which", return_value=None), patch.dict(os.environ, {flag: "false"}, clear=True):
                with self.assertRaisesRegex(ReviewError, "rtk is required"):
                    command(["git", "status"], Path.cwd())

    def test_prompt_scope_and_finite_review_budget_are_input_bound(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            args = Namespace(base="origin/master", requirements=None)
            with patch.object(local_review, "source_snapshot", return_value=inputs()["source"]), patch.object(local_review, "issue_context", return_value=inputs()["issues"]), patch.object(local_review, "gate_configuration", return_value={}):
                before = local_review.build_inputs(root, args, [89])
                with patch.object(local_review, "REVIEW_TIMEOUT_SECONDS", 1801):
                    after = local_review.build_inputs(root, args, [89])
                self.assertNotEqual(before["prompt_sha256"], after["prompt_sha256"])
                with self.assertRaisesRegex(ReviewError, "another input|stale"):
                    validate_receipt(receipt_payload(before, review(before), TEST_REVIEWED_HEAD_SHA), after)
            prompt = local_review.review_prompt()
            self.assertLess(local_review.REVIEW_ANALYSIS_SECONDS, local_review.REVIEW_TIMEOUT_SECONDS)
            self.assertIn("blocked/FAIL", prompt)
            self.assertIn("runtime 60秒/close 5秒", prompt)
            self.assertTrue(all(check in prompt for check in CHECKS))

    def test_review_request_carries_deadline_and_timeout_rejects_receipt(self) -> None:
        value = inputs()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            receipt = root / "receipt.json"
            args = Namespace()
            def timed_out(
                arguments: list[str],
                _root: Path,
                _environment: dict[str, str],
                prompt: str,
                diagnostic: Path,
            ) -> None:
                payload = json.loads(prompt.split("固定入力:\n", 1)[1])
                budget = payload["review_budget"]
                self.assertEqual(budget["process_timeout_seconds"], 1800)
                self.assertEqual(budget["analysis_seconds"], 1500)
                self.assertIn("+00:00", budget["analysis_deadline_utc"])
                diagnostic.write_text("partial review; not a PASS")
                raise subprocess.TimeoutExpired(arguments, 1800)
            with patch.object(local_review, "command", return_value=TEST_REVIEWED_HEAD_SHA + "\n"), \
                    patch.object(local_review, "compact_input", return_value={"input_sha256": digest(value)}), \
                    patch.object(local_review, "run_review_process", side_effect=timed_out):
                with self.assertRaisesRegex(ReviewError, "exceeded 1800s; no receipt accepted; inspect"):
                    local_review.obtain_receipt(root, args, receipt, value, [89])
            self.assertFalse(receipt.exists())
            self.assertFalse(receipt.with_suffix(".review.json").exists())
            self.assertTrue((root / "review.lock").is_file())
            with review_lock(root / "review.lock"):
                pass
            self.assertEqual(json.loads((root / "last-input.json").read_text()), value)
            self.assertEqual((root / "last-codex-stderr.log").read_text(), "partial review; not a PASS")

    def test_windows_review_process_uses_job_supervisor(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            diagnostic = root / "stderr.log"
            with patch.object(os, "name", "nt"), \
                    patch.object(local_review, "run_windows_review_process", return_value=17) as windows:
                result = local_review.run_review_process(
                    ["codex", "exec"], root, {"SAFE": "1"}, "review prompt", diagnostic
                )
            self.assertEqual(result, 17)
            windows.assert_called_once_with(
                ["codex", "exec"], root, {"SAFE": "1"}, "review prompt", diagnostic,
                local_review.REVIEW_TIMEOUT_SECONDS,
            )
