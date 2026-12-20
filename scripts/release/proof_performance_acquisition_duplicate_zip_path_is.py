from __future__ import annotations

from proof_performance_acquisition_test_fixture import PerformanceAcquisitionTestFixture


class PerformanceAcquisitionTestDuplicateZipPathIsCases(PerformanceAcquisitionTestFixture):
    def test_duplicate_zip_path_is_rejected_before_extraction(self) -> None:
        with self.assertRaisesRegex(ValueError, "unsafe/duplicate archive path"):
            self.acquire_case("duplicate_zip")
        self.assertFalse((self.destination / "bundle.json").exists())

    def test_run_attempt_change_invalidates_acquisition_receipt(self) -> None:
        with self.assertRaisesRegex(ValueError, "run changed during acquisition"):
            self.acquire_case("run_attempt_changed")
        self.assertFalse((self.destination / "acquisition.json").exists())
