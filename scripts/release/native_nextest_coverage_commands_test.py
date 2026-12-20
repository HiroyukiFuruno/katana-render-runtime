from __future__ import annotations

from pathlib import Path
import unittest
import uuid

import native_nextest_coverage_commands as commands


class RootCoverageCommandTests(unittest.TestCase):
    def test_full_and_retry_keep_the_same_complete_scope(self) -> None:
        repo = Path("/krr")
        parent = str(uuid.uuid4())
        full = commands.nextest_arguments(repo, "2", None)
        retry = commands.nextest_arguments(repo, "2", parent)
        self.assertEqual(retry, [*full, "-R", parent])
        for required in (
            "--workspace", "--all-targets", "--all-features", "--locked",
            "--no-report", "--no-fail-fast",
        ):
            self.assertIn(required, full)
        self.assertEqual(full[full.index("--cargo-profile") + 1], "krr-coverage")
        self.assertEqual(full[full.index("--retries") + 1], "0")
        self.assertEqual(full[-1], "--test-threads=2")
        self.assertNotIn("--no-clean", full)
        self.assertFalse(any(
            argument.startswith("--test-threads=")
            for argument in commands.nextest_arguments(repo, "", None)
        ))

    def test_retry_never_resolves_a_mutable_latest_or_prefix(self) -> None:
        for parent in ("latest", "12345678", "../record", str(uuid.uuid4()).upper()):
            with self.subTest(parent=parent), self.assertRaises(ValueError):
                commands.nextest_arguments(Path("/krr"), "2", parent)
        for threads in ("0", "-1", "2.5", "two"):
            with self.subTest(threads=threads), self.assertRaises(ValueError):
                commands.nextest_arguments(Path("/krr"), threads, None)

    def test_report_is_bound_to_the_fixed_target_output(self) -> None:
        self.assertEqual(commands.clean_arguments(), [
            "llvm-cov", "clean", "--workspace", "--profraw-only",
        ])
        arguments = commands.report_arguments(Path("/krr"))
        self.assertEqual(arguments, [
            "llvm-cov", "report", "--workspace", "--profile", "krr-coverage", "--locked", "--json",
            "--show-missing-lines", "--ignore-filename-regex",
            commands.root_coverage_ignore_regex(Path("/krr")), "--output-path",
            "/krr/tmp/quality/standalone-performance-coverage/root.json",
        ])
