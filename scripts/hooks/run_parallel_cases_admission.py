from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import io
from pathlib import Path
from unittest import mock

import run_parallel_checks as bridge
from run_parallel_checks import run_checks
from run_parallel_cases_fixture import HEAD, ROOT, MoonBridgeFixture


class MoonAdmissionTest(MoonBridgeFixture):
    def test_runs_fixed_moon_command_and_consumes_bound_verification_proof(self) -> None:
        result, calls, request, actual_calls = self.run_isolated()
        self.assertEqual(result, 0)
        self.assertEqual(len(calls), 2)
        self.assertIsNotNone(request)
        assert request is not None
        self.assertEqual(
            set(request),
            {
                "schema",
                "preflightText",
                "reportText",
                "reportSha256",
                "inputSha256Before",
                "inputSha256After",
                "headBefore",
                "headAfter",
                "startedNs",
                "finishedNs",
                "reportMtimeNs",
            },
        )
        self.assertEqual(request["schema"], 1)
        self.assertEqual(request["headBefore"], HEAD)
        self.assertEqual(request["headAfter"], HEAD)
        self.assertEqual(request["inputSha256Before"], bridge._authority_sha256(ROOT))
        self.assertEqual(request["inputSha256After"], request["inputSha256Before"])
        for key in ("startedNs", "finishedNs", "reportMtimeNs"):
            self.assertIsInstance(request[key], str)
            self.assertTrue(str(request[key]).isdecimal())
        self.assertEqual(
            actual_calls[0][0],
            [
                "bun",
                "run",
                "moon",
                "--concurrency",
                "4",
                "exec",
                "krr:coverage",
                "--on-failure",
                "bail",
                "--no-actions",
            ],
        )
        self.assertEqual(actual_calls[1][0], bridge.VERIFY_COMMAND)
        self.assertFalse(actual_calls[0][1]["shell"])
        self.assertFalse(actual_calls[1][1]["shell"])
        self.run_preflight.assert_called_once_with(ROOT)

    def test_preflight_nonzero_code_stops_before_moon(self) -> None:
        result, calls, request, actual_calls = self.run_isolated(preflight_return=37)
        self.assertEqual(result, 37)
        self.assertEqual(len(calls), 0)
        self.assertIsNone(request)
        self.assertEqual(actual_calls, [])

    def test_preflight_duplicate_json_is_rejected_before_moon(self) -> None:
        result, calls, request, _ = self.run_isolated(duplicate_preflight=True)
        self.assertEqual(result, 1)
        self.assertEqual(len(calls), 0)
        self.assertIsNone(request)

    def test_admission_rejection_stops_before_moon(self) -> None:
        result, calls, request, actual_calls = self.run_isolated(preflight_error=True)
        self.assertEqual(result, 1)
        self.assertEqual(len(calls), 0)
        self.assertIsNone(request)
        self.assertEqual(actual_calls, [])

    def test_runner_requires_repository_root_working_directory(self) -> None:
        with (
            mock.patch.object(Path, "cwd", return_value=ROOT.parent),
            mock.patch("subprocess.run") as run,
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()),
        ):
            self.assertEqual(run_checks(1), 1)
        run.assert_not_called()
