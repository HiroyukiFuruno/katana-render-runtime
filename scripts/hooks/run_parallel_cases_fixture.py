from __future__ import annotations

from contextlib import ExitStack, redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest import mock

import run_parallel_checks as bridge
from local_review_state import ReviewError
from run_parallel_checks import run_checks


ROOT = Path(__file__).resolve().parents[2]
EVIDENCE_DIR = ROOT / "tmp/quality/moon-terminal-runner-implementation-r1"
HEAD = "a" * 40
EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)


def success_proof(request: dict[str, object]) -> str:
    proof = {
        "schema": 1,
        "status": "verified",
        "reportSha256": request["reportSha256"],
        "inputSha256": request["inputSha256Before"],
        "head": request["headBefore"],
        "startedNs": request["startedNs"],
        "finishedNs": request["finishedNs"],
        "reportMtimeNs": request["reportMtimeNs"],
    }
    return json.dumps(proof)


class MoonBridgeFixture(unittest.TestCase):
    def run_isolated(
        self,
        *,
        report_text: str | None = '{"status":"completed"}',
        prior_report: str | None = None,
        preflight_return: int = 0,
        preflight_text: str | None = None,
        moon_return: int = 0,
        verifier_return: int = 0,
        verifier_stdout: str | None = None,
        authority_hashes: list[dict[str, str]] | None = None,
        head_values: list[str] | None = None,
        duplicate_preflight: bool = False,
        lock_contention: bool = False,
        preflight_error: bool = False,
    ) -> tuple[
        int,
        list[tuple[list[str], dict[str, object]]],
        dict[str, object] | None,
        list[tuple[list[str], dict[str, object]]],
    ]:
        with tempfile.TemporaryDirectory(dir=EVIDENCE_DIR) as temporary:
            temp_root = Path(temporary)
            report_path = temp_root / "runReport.json"
            lock_path = temp_root / "krr-terminal-report.lock"
            report_relative = report_path.relative_to(ROOT)
            lock_relative = lock_path.relative_to(ROOT)
            if prior_report is not None:
                report_path.write_text(prior_report, encoding="utf-8")
                old_ns = time.time_ns() - 1_000_000_000
                os.utime(report_path, ns=(old_ns, old_ns))

            actual_hashes = bridge._authority_sha256(ROOT)
            if preflight_text is None:
                preflight_text = json.dumps(
                    {
                        "schema": 1,
                        "staticContractOnly": True,
                        "errors": [],
                        "moonRunContract": {"inputSha256": actual_hashes},
                    }
                )
            if duplicate_preflight:
                preflight_text = preflight_text.replace(
                    '"schema": 1,', '"schema": 1, "schema": 1,', 1
                )
            calls: list[tuple[list[str], dict[str, object]]] = []
            received_request: dict[str, object] | None = None

            def fake_run(arguments: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                nonlocal received_request
                calls.append((arguments, kwargs))
                if arguments == ["bun", "scripts/html/harness-contract-cli.ts"]:
                    return subprocess.CompletedProcess(
                        arguments,
                        preflight_return,
                        stdout=preflight_text,
                        stderr="",
                    )
                if arguments[:3] == ["bun", "run", "moon"]:
                    if report_text is not None and moon_return == 0:
                        report_path.write_text(report_text, encoding="utf-8")
                        now_ns = time.time_ns()
                        os.utime(report_path, ns=(now_ns, now_ns))
                    return subprocess.CompletedProcess(arguments, moon_return, stdout="", stderr="")
                if arguments == bridge.VERIFY_COMMAND:
                    raw_request = kwargs.get("input")
                    if not isinstance(raw_request, str):
                        self.fail("verification request was not text")
                    parsed = json.loads(raw_request)
                    if not isinstance(parsed, dict):
                        self.fail("verification request was not an object")
                    received_request = parsed
                    proof_text = verifier_stdout if verifier_stdout is not None else success_proof(parsed)
                    return subprocess.CompletedProcess(
                        arguments,
                        verifier_return,
                        stdout=proof_text,
                        stderr="",
                    )
                self.fail(f"unexpected subprocess command: {arguments!r}")

            with ExitStack() as stack:
                stack.enter_context(mock.patch.object(bridge, "REPORT_RELATIVE_PATH", report_relative))
                stack.enter_context(mock.patch.object(bridge, "LOCK_RELATIVE_PATH", lock_relative))
                if authority_hashes is not None:
                    stack.enter_context(
                        mock.patch.object(bridge, "_authority_sha256", side_effect=authority_hashes)
                    )
                stack.enter_context(
                    mock.patch.object(
                        bridge,
                        "_head",
                        side_effect=head_values if head_values is not None else [HEAD] * 4,
                    )
                )
                if lock_contention:
                    stack.enter_context(
                        mock.patch(
                            "run_parallel_checks.review_lock",
                            side_effect=ReviewError(
                                "another local review is active; do not start recursive reviews"
                            ),
                        )
                    )
                stack.enter_context(mock.patch("subprocess.run", side_effect=fake_run))
                preflight_result = subprocess.CompletedProcess(
                    ["bun", "scripts/html/harness-contract-cli.ts"],
                    preflight_return,
                    stdout=preflight_text,
                    stderr="",
                )
                self.run_preflight = stack.enter_context(
                    mock.patch.object(
                        bridge,
                        "run_preflight",
                        side_effect=ReviewError("admission rejected") if preflight_error else None,
                        return_value=preflight_result,
                    )
                )
                with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    result = run_checks(4)
            return result, calls, received_request, calls
