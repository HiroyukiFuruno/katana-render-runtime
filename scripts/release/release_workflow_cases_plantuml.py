from __future__ import annotations

import unittest
from release_workflow_cases_base import ReleaseWorkflowContractBase, PLANTUML_FIXTURE_SHA256


class ReleaseWorkflowPlantumlTest(ReleaseWorkflowContractBase):
    def test_plantuml_install_recovers_from_a_transient_http_failure(self) -> None:
        completed, output, attempts = self.run_plantuml_install(
            failures=1,
            expected_checksum=PLANTUML_FIXTURE_SHA256,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(
            attempts,
            ("repo.maven.apache.org", "maven-central.storage-download.googleapis.com"),
        )
        self.assertEqual(output.read_text(encoding="utf-8"), "fixture")

    def test_plantuml_install_fails_closed_after_bounded_retries(self) -> None:
        completed, output, attempts = self.run_plantuml_install(
            failures=3,
            expected_checksum=PLANTUML_FIXTURE_SHA256,
        )
        self.assertNotEqual(completed.returncode, 0)
        self.assertEqual(len(attempts), 3)
        self.assertFalse(output.exists())

    def test_plantuml_install_keeps_checksum_validation_after_recovery(self) -> None:
        completed, output, attempts = self.run_plantuml_install(
            failures=1,
            expected_checksum=PLANTUML_FIXTURE_SHA256,
            payload="corrupt",
        )
        self.assertNotEqual(completed.returncode, 0)
        self.assertEqual(len(attempts), 2)
        self.assertFalse(output.exists())

    def test_plantuml_install_reuses_only_a_checksum_verified_jar(self) -> None:
        for cached_bytes, expected_attempts in ((b"fixture", 0), (b"corrupt", 1)):
            with self.subTest(cached_bytes=cached_bytes):
                completed, output, attempts = self.run_plantuml_install(
                    failures=0,
                    expected_checksum=PLANTUML_FIXTURE_SHA256,
                    cached_bytes=cached_bytes,
                )
                self.assertEqual(completed.returncode, 0, completed.stderr)
                self.assertEqual(len(attempts), expected_attempts)
                self.assertEqual(output.read_bytes(), b"fixture")


if __name__ == "__main__":
    unittest.main()
