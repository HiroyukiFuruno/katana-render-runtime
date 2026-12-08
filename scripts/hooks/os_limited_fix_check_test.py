"""Contract tests for the OS-limited correction check."""

from __future__ import annotations

import json
import os
from contextlib import redirect_stderr, redirect_stdout
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from typing import cast
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import os_limited_fix_check as check


class OsLimitedFixCheckContractTest(unittest.TestCase):
    def test_selected_requires_a_nonempty_unique_exact_case_list(self) -> None:
        with mock.patch.dict(
            os.environ,
            {"KRR_OS_FIX_RUST_CASES": '["crate::module::case_a", "crate::module::case_b"]'},
        ):
            self.assertEqual(
                check.selected("KRR_OS_FIX_RUST_CASES", check.RUST_CASE),
                ["crate::module::case_a", "crate::module::case_b"],
            )
        for value in ("[]", "{}", '["crate::module::case-a"]',
                      '["crate::module::case_a", "crate::module::case_a"]'):
            with self.subTest(value=value), mock.patch.dict(
                os.environ, {"KRR_OS_FIX_RUST_CASES": value}
            ), self.assertRaisesRegex(ValueError, "KRR_OS_FIX_RUST_CASES"):
                check.selected("KRR_OS_FIX_RUST_CASES", check.RUST_CASE)

    def test_verify_rust_cases_requires_the_exact_nextest_pass_catalog(self) -> None:
        cases = ["crate::module::case_a", "crate::module::case_b"]
        observed = (
            "\x1b[32mPASS [ 0.12s] (1/2) test_binary crate::module::case_a\n"
            "PASS [1.00s] (2/2) test_binary crate::module::case_b\n"
        )
        check.verify_rust_cases(observed, cases)
        with self.assertRaisesRegex(ValueError, "PASS catalog"):
            check.verify_rust_cases(observed.replace("case_b", "case_c"), cases)

    def test_verify_python_cases_requires_each_requested_case_to_pass(self) -> None:
        cases = ["module.TestCase.test_a", "module.TestCase.test_b"]
        observed = (
            "test_a (module.TestCase.test_a) ... ok\n"
            "test_b (module.TestCase.test_b) ... ok\n"
            "Ran 2 tests in 0.001s\n\nOK\n"
        )
        check.verify_python_cases(observed, cases)
        for status in ("skipped", "expected failure", "unexpected success", "FAIL", "ERROR"):
            with self.subTest(status=status), self.assertRaisesRegex(ValueError, "exact passing"):
                check.verify_python_cases(
                    observed.replace("... ok", f"... {status}", 1), cases
                )
        with self.assertRaisesRegex(ValueError, "executed test count"):
            check.verify_python_cases(observed.replace("Ran 2", "Ran 0"), cases)

    def test_python_case_catalog_matches_an_actual_verbose_unittest_run(self) -> None:
        cases = [
            "scripts.hooks.os_limited_fix_check_test.OsLimitedFixCheckContractTest"
            ".test_selected_requires_a_nonempty_unique_exact_case_list",
            "scripts.hooks.os_limited_fix_check_test.OsLimitedFixCheckContractTest"
            ".test_changed_languages_rejects_an_unsupported_product_scope",
        ]
        result = subprocess.run(
            [sys.executable, "-m", "unittest", "-v", *cases],
            cwd=Path.cwd(),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        check.verify_python_cases(result.stdout + result.stderr, cases)

    def test_verify_bun_tests_rejects_zero_or_non_passing_results(self) -> None:
        check.verify_bun_tests("2 pass\n0 fail\n0 skip\n0 todo\n")
        for label in ("fail", "skip", "todo"):
            with self.subTest(label=label), self.assertRaisesRegex(ValueError, "non-passing"):
                counts = {name: (1 if name == label else 0) for name in ("fail", "skip", "todo")}
                check.verify_bun_tests(
                    "2 pass\n"
                    f"{counts['fail']} fail\n{counts['skip']} skip\n{counts['todo']} todo\n"
                )
        with self.assertRaisesRegex(ValueError, "passing test"):
            check.verify_bun_tests("0 pass\n0 fail\n0 skip\n0 todo\n")

    def test_run_records_argv_before_execution_and_separates_success_streams(self) -> None:
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        run_dir = Path(holder.name)

        def successful_run(argv: tuple[str, ...], **kwargs: object) -> subprocess.CompletedProcess[str]:
            records = list(run_dir.glob("command-*/argv.json"))
            self.assertEqual(len(records), 1)
            payload = cast(dict[str, object], json.loads(records[0].read_text(encoding="utf-8")))
            self.assertEqual(payload["argv"], ["quality", "--check"])
            stdout = kwargs["stdout"]
            stderr = kwargs["stderr"]
            self.assertIsInstance(stdout, io.BufferedWriter)
            self.assertIsInstance(stderr, io.BufferedWriter)
            cast(io.BufferedWriter, stdout).write(b"out\n")
            cast(io.BufferedWriter, stderr).write(b"err\n")
            return subprocess.CompletedProcess(argv, 0)

        stdout = io.StringIO()
        stderr = io.StringIO()
        with mock.patch.object(subprocess, "run", side_effect=successful_run), \
                redirect_stdout(stdout), redirect_stderr(stderr):
            observed = check.run("quality", "--check", run_dir=run_dir)
        record = next(run_dir.glob("command-*"))
        self.assertEqual(observed, "out\nerr\n")
        self.assertEqual(stdout.getvalue(), "out\n")
        self.assertEqual(stderr.getvalue(), "err\n")
        self.assertEqual((record / "stdout.raw").read_bytes(), b"out\n")
        self.assertEqual((record / "stderr.raw").read_bytes(), b"err\n")
        result = cast(dict[str, object], json.loads(
            (record / "result.json").read_text(encoding="utf-8")
        ))
        self.assertEqual(result["exit_code"], 0)

    def test_run_persists_failed_exit_code_and_streams_before_raising(self) -> None:
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        run_dir = Path(holder.name)
        def failed_run(argv: tuple[str, ...], **kwargs: object) -> subprocess.CompletedProcess[str]:
            cast(io.BufferedWriter, kwargs["stdout"]).write(b"failed out\n")
            cast(io.BufferedWriter, kwargs["stderr"]).write(b"failed err\n")
            return subprocess.CompletedProcess(argv, 23)

        with mock.patch.object(subprocess, "run", side_effect=failed_run):
            with self.assertRaises(subprocess.CalledProcessError):
                check.run("quality", "--check", run_dir=run_dir)
        record = next(run_dir.glob("command-*"))
        result = cast(dict[str, object], json.loads(
            (record / "result.json").read_text(encoding="utf-8")
        ))
        self.assertEqual(result["exit_code"], 23)
        self.assertEqual((record / "stdout.raw").read_bytes(), b"failed out\n")
        self.assertEqual((record / "stderr.raw").read_bytes(), b"failed err\n")

    def test_changed_languages_rejects_an_unsupported_product_scope(self) -> None:
        with mock.patch.object(
            check,
            "changed_files",
            return_value=["scripts/hooks/check.py", "crates/example/src/lib.rs"],
        ):
            self.assertEqual(
                check.changed_languages("a" * 40, "b" * 40), {"python", "rust"}
            )
        with mock.patch.object(check, "changed_files", return_value=["src/index.js"]):
            with self.assertRaisesRegex(ValueError, "does not accept this change"):
                check.changed_languages("a" * 40, "b" * 40)

    def test_actual_diff_cover_accepts_a_fully_covered_changed_line(self) -> None:
        repo, base, head = self._git_fixture()
        status, summary = self._run_diff_cover(
            repo, base, "SF:scripts/changed.py\nDA:1,1\nDA:2,1\n"
        )
        self.assertEqual(status, 0)
        self.assertEqual(summary["total_num_violations"], 0)
        self.assertEqual(head, self._git(repo, "rev-parse", "HEAD"))

    def test_actual_diff_cover_rejects_a_missed_changed_line(self) -> None:
        repo, base, _ = self._git_fixture()
        status, summary = self._run_diff_cover(
            repo, base, "SF:scripts/changed.py\nDA:1,1\nDA:2,0\n"
        )
        self.assertNotEqual(status, 0)
        self.assertEqual(summary["total_num_violations"], 1)

    def test_write_receipt_records_local_unmapped_sources(self) -> None:
        output = self._receipt_fixture({"total_num_lines": 2, "total_num_violations": 0})
        with mock.patch.object(
            check,
            "changed_files",
            return_value=["scripts/hooks/changed.py"],
        ):
            check.write_receipt(output, "a" * 40, "b" * 40, [output / "report.lcov"], False)
        receipt = cast(dict[str, object], json.loads(
            (output / "receipt.json").read_text(encoding="utf-8")
        ))
        self.assertEqual(receipt["unmapped"], ["scripts/hooks/changed.py"])
        self.assertEqual(receipt["phase"], "local")

    def test_write_receipt_rejects_missed_lines_and_target_unmapped_sources(self) -> None:
        missed = self._receipt_fixture({"total_num_lines": 2, "total_num_violations": 1})
        with mock.patch.object(check, "changed_files", return_value=[]):
            with self.assertRaisesRegex(ValueError, "zero missed executable lines"):
                check.write_receipt(
                    missed, "a" * 40, "b" * 40, [missed / "report.lcov"], True
                )

        target = self._receipt_fixture({"total_num_lines": 2, "total_num_violations": 0})
        with mock.patch.object(
            check,
            "changed_files",
            return_value=["scripts/hooks/changed.py"],
        ):
            with self.assertRaisesRegex(ValueError, "target OS does not measure"):
                check.write_receipt(
                    target, "a" * 40, "b" * 40, [target / "report.lcov"], True
                )

    def _receipt_fixture(self, summary: dict[str, int]) -> Path:
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        output = Path(holder.name)
        (output / "report.lcov").write_text(
            "SF:scripts/hooks/os_limited_fix_check.py\nDA:1,1\nend_of_record\n",
            encoding="utf-8",
        )
        (output / "diff.json").write_text(json.dumps(summary), encoding="utf-8")
        return output

    def _git_fixture(self) -> tuple[Path, str, str]:
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        repo = Path(holder.name)
        self._git(repo, "init", "--quiet")
        self._git(repo, "config", "user.email", "test@example.invalid")
        self._git(repo, "config", "user.name", "OS Fix Check Test")
        source = repo / "scripts/changed.py"
        source.parent.mkdir(parents=True)
        source.write_text("value = 1\n", encoding="utf-8")
        self._git(repo, "add", "scripts/changed.py")
        self._git(repo, "commit", "--quiet", "-m", "base")
        base = self._git(repo, "rev-parse", "HEAD")
        source.write_text("value = 1\nvalue = 2\n", encoding="utf-8")
        self._git(repo, "add", "scripts/changed.py")
        self._git(repo, "commit", "--quiet", "-m", "head")
        return repo, base, self._git(repo, "rev-parse", "HEAD")

    def _run_diff_cover(
        self, repo: Path, base: str, lcov: str
    ) -> tuple[int, dict[str, object]]:
        report = repo / "coverage.lcov"
        summary = repo / "diff.json"
        report.write_text(f"{lcov}end_of_record\n", encoding="utf-8")
        result = subprocess.run(
            [
                *check.DIFF_COVER,
                str(report),
                "--compare-branch",
                base,
                "--fail-under",
                "100",
                "--show-uncovered",
                "--format",
                f"json:{summary}",
            ],
            cwd=repo,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )
        payload = cast(dict[str, object], json.loads(summary.read_text(encoding="utf-8")))
        return result.returncode, payload

    @staticmethod
    def _git(repo: Path, *args: str) -> str:
        return subprocess.check_output(
            ["git", "-C", str(repo), *args], text=True
        ).strip()


if __name__ == "__main__":
    unittest.main()
