from __future__ import annotations

from dataclasses import replace
import os
from unittest.mock import patch

from cargo_capacity_guard_library_alias_ownership import (
    library_alias_groups,
)
from cargo_capacity_guard_lock import ProfileLocks, evict_artifacts
from cargo_capacity_guard_build_script_ownership import source_pin
from cargo_capacity_guard_selected_cache_ownership import SelectedCacheOwner, SelectedCacheOwnership
from cargo_capacity_guard_library_alias_ownership_test_archive_fixtures import ArchiveBase


class LibraryAliasTests(ArchiveBase):
    def test_insufficient_safe_objects_do_not_fall_back_to_old_flags_groups(self) -> None:
        proof, object_groups = self.old_flags_object_groups(1)
        proof, capture = self.with_debug_capture(proof)
        needed_bytes = self.allocated_object_bytes(object_groups[0]) + 1
        groups = library_alias_groups(proof, self.census(), set(), [], needed_bytes=needed_bytes)
        self.assertIsNone(capture.snapshot)
        self.assertTrue(self.metadata_groups(groups))
        self.assertFalse(self.selected_object_paths(groups))

    def test_consumed_old_flags_objects_and_insufficient_safe_capacity_do_not_fall_back(self) -> None:
        proof, object_groups = self.old_flags_object_groups(2)
        consumed = next(path for path in object_groups[0] if path.parent == self.deps)
        proof, capture = self.with_debug_capture(proof, (consumed,))
        needed_bytes = self.allocated_object_bytes(object_groups[1]) + 1
        groups = library_alias_groups(proof, self.census(), set(), [], needed_bytes=needed_bytes)
        self.assertIsNone(capture.snapshot)
        self.assertTrue(self.metadata_groups(groups))
        self.assertFalse(self.selected_object_paths(groups))

    def test_positive_debug_capture_keeps_safe_base_object_group(self) -> None:
        proof, objects = self.base_object_group()
        proof, capture = self.with_debug_capture(proof)
        groups = library_alias_groups(proof, self.census(), set(), [], needed_bytes=0)
        self.assertIsNotNone(capture.snapshot)
        self.assertEqual(self.selected_object_paths(groups), set(objects))

    def test_source_input_drift_is_not_hidden(self) -> None:
        def changed() -> None:
            raise RuntimeError("input drift")
        with self.assertRaisesRegex(RuntimeError, "input drift"):
            self.groups(replace(self.proof, verify=changed))

    def test_dryrun_counts_closed_inode_once_and_preserves_bytes(self) -> None:
        result = self.evict(True)
        self.assertNotIn("error", result)
        self.assertEqual(result["deleted_files"], 0)
        self.assertEqual(set(result["candidate_paths"]), {
            str(path.relative_to(self.target)) for path in (
                self.alias, self.metadata, self.session / "dep-graph.bin", self.session / "query-cache.bin",
            )
        })
        self.assertTrue(self.metadata.exists())

    def test_busy_session_lock_keeps_the_metadata_group(self) -> None:
        with patch("cargo_capacity_guard_lock._acquire_incremental_session_lock", return_value=None):
            self.assertIn("insufficient", self.evict(True).get("error", ""))

    def test_protected_session_work_product_or_object_keeps_all(self) -> None:
        for path in (self.object, self.session / "work-products.bin", self.alias):
            with self.subTest(path=path):
                self.assertIn("insufficient", self.evict(True, (path,)).get("error", ""))

    def test_directory_protection_blocks_current_shared_library_alias(self) -> None:
        self.assertIn("insufficient", self.evict(True, (self.deps,)).get("error", ""))

    def test_unknown_or_incomplete_session_schema_is_retained(self) -> None:
        (self.session / "unexpected").write_bytes(b"unknown")
        self.assertIn("insufficient", self.evict(True).get("error", ""))

    def test_epoch_and_owner_identity_are_mandatory(self) -> None:
        with ProfileLocks(self.target) as epoch:
            code, result = evict_artifacts(self.target, 0, 1, True, (self.protected,), epoch,
                retained_profiles=(self.profile,), selected_package_profiles=(self.profile,),
                library_alias_ownership=self.proof)
            self.assertEqual(code, 1)
            self.assertIn("bound", result.get("error", ""))

    def test_fixture_purge_invalidates_indexes_before_metadata_and_preserves_outputs(self) -> None:
        unlinked: list[str] = []
        original = os.unlink

        def observe(path: str, *, dir_fd: int | None = None) -> None:
            unlinked.append(path)
            original(path, dir_fd=dir_fd)

        with patch("cargo_capacity_guard_lock.os.unlink", side_effect=observe):
            self.assertNotIn("error", self.evict(False))
        self.assertLess(unlinked.index("dep-graph.bin"), unlinked.index("metadata.rmeta"))
        self.assertLess(unlinked.index("query-cache.bin"), unlinked.index(self.alias.name))
        self.assertTrue(self.object.exists())
        self.assertTrue((self.session / "work-products.bin").exists())
        self.assertTrue(self.protected.exists())
        self.assertTrue((self.profile / ".fingerprint").is_dir())

    def test_combined_transaction_adds_latest_optional_indices_without_duplicate_aliases(self) -> None:
        source = self.root / "lib.rs"
        source.write_bytes(b"unit graph source")
        cache = SelectedCacheOwnership(self.root, self.target, self.profile,
            (SelectedCacheOwner("library-", "library", "unit-package", source_pin(source), source_pin(source)),),
            self.proof.verify)
        self.proof = replace(self.proof, cache=cache)
        latest = self.owner / ("s-0000000002-0000002-" + "b" * 25)
        latest.mkdir()
        (self.owner / "s-0000000002-0000002.lock").write_bytes(b"")
        for name in ("metadata.rmeta", "work-products.bin", "saved.o"):
            (latest / name).write_bytes(b"preserved latest output")
        for name in ("dep-graph.bin", "query-cache.bin"):
            (latest / name).write_bytes(b"optional index" * 4096)
        with ProfileLocks(self.target) as epoch:
            epoch.input_check = self.proof.verify
            code, result = evict_artifacts(self.target, 0, 20000, True, (self.protected,), epoch,
                retained_profiles=(self.profile,), selected_package_profiles=(self.profile,),
                library_alias_ownership=self.proof, selected_cache_ownership=cache)
        self.assertEqual(code, 0, result.get("error"))
        paths = result["candidate_paths"]
        self.assertEqual(len(paths), len(set(paths)))
        self.assertIn(str((latest / "query-cache.bin").relative_to(self.target)), paths)
        self.assertNotIn(str((latest / "metadata.rmeta").relative_to(self.target)), paths)
        expected = {self.alias, self.metadata, self.session / "dep-graph.bin", self.session / "query-cache.bin",
                    latest / "dep-graph.bin", latest / "query-cache.bin"}
        inodes = {(p.stat().st_dev, p.stat().st_ino): p.stat().st_blocks * 512 for p in expected}
        self.assertEqual(result["estimated_candidate_bytes"], sum(inodes.values()))
        with ProfileLocks(self.target) as epoch:
            epoch.input_check = self.proof.verify
            code, result = evict_artifacts(self.target, 0, 20000, False, (self.protected,), epoch,
                retained_profiles=(self.profile,), selected_package_profiles=(self.profile,),
                library_alias_ownership=self.proof, selected_cache_ownership=cache)
        self.assertEqual(code, 0, result.get("error"))
        for name in ("metadata.rmeta", "work-products.bin", "saved.o"):
            self.assertTrue((latest / name).exists())
        self.assertFalse((latest / "query-cache.bin").exists())
