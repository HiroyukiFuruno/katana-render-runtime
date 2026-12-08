"""Contract tests for the OS-limited correction check."""

from __future__ import annotations

import json
import os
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
