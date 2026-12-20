from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest import mock

import run_parallel_checks as bridge
from local_review_lock import review_lock
from run_parallel_checks import main, run_checks
from run_parallel_cases_fixture import EVIDENCE_DIR, HEAD, ROOT, MoonBridgeFixture


class MoonExecutionTest(MoonBridgeFixture):
    def test_lock_contention_prevents_moon_start(self) -> None:
        result, calls, request, _ = self.run_isolated(lock_contention=True)
        self.assertEqual(result, 1)
        self.assertEqual(len(calls), 0)
        self.assertIsNone(request)

    def test_moon_interruption_propagates_and_lock_releases(self) -> None:
        with tempfile.TemporaryDirectory(dir=EVIDENCE_DIR) as temporary:
            temp_root = Path(temporary)
            lock_path = temp_root / "krr-terminal-report.lock"
            lock_relative = lock_path.relative_to(ROOT)
            report_relative = (temp_root / "runReport.json").relative_to(ROOT)
            preflight = subprocess.CompletedProcess(
                args=[], returncode=0, stdout=json.dumps({
                    "schema": 1,
                    "staticContractOnly": True,
                    "errors": [],
                    "moonRunContract": {"inputSha256": bridge._authority_sha256(ROOT)},
                }), stderr=""
            )
            with (
                mock.patch.object(bridge, "REPORT_RELATIVE_PATH", report_relative),
                mock.patch.object(bridge, "LOCK_RELATIVE_PATH", lock_relative),
                mock.patch.object(bridge, "_head", return_value=HEAD),
                mock.patch(
                    "subprocess.run",
                    side_effect=[preflight, KeyboardInterrupt],
                ) as run,
            ):
                with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    with self.assertRaises(KeyboardInterrupt):
                        run_checks(1)
            with review_lock(lock_path):
                pass
            self.assertEqual(run.call_count, 2)

    def test_rejects_nonpositive_job_counts_before_starting_bridge(self) -> None:
        with mock.patch("subprocess.run") as run:
            for jobs in (0, -1):
                with self.subTest(jobs=jobs), self.assertRaises(ValueError):
                    run_checks(jobs)
            run.assert_not_called()

    def test_cli_passes_jobs_to_the_bridge(self) -> None:
        with (
            mock.patch.object(sys, "argv", ["run_parallel_checks.py", "--jobs", "5"]),
            mock.patch("run_parallel_checks.run_checks", return_value=19) as check,
        ):
            self.assertEqual(main(), 19)
        check.assert_called_once_with(5)

    def test_cli_rejects_nonpositive_jobs_before_starting_the_bridge(self) -> None:
        with (
            mock.patch.object(sys, "argv", ["run_parallel_checks.py", "--jobs", "0"]),
            mock.patch("run_parallel_checks.run_checks") as check,
        ):
            with self.assertRaises(SystemExit) as raised:
                main()
        self.assertEqual(raised.exception.code, 2)
        check.assert_not_called()
