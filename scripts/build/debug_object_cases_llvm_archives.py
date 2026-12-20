from __future__ import annotations

from pathlib import Path
import shutil

from cargo_capacity_guard_debug_object_ownership import create_debug_object_ownership
from cargo_capacity_guard_lock import ProfileLocks, _fingerprint_files, evict_artifacts
from debug_object_cases_llvm_fixture import ActualLLVMFixture


class LLVMArchiveConsumers(ActualLLVMFixture):
    def test_actual_llvm_archive_map_and_finite_transaction_preserve_every_other_artifact(
        self,
    ) -> None:
        self.assertIsNotNone(self.proof.debug_objects)
        self.assertEqual(self.object.stat().st_nlink, 1)
        with ProfileLocks(self.target, self.proof.verify) as epoch:
            files = _fingerprint_files(self.target, self.target.stat().st_dev)[0]
            before = {path: path.read_bytes() for path, _ in files}
            fixture_groups = self.fixture_object_index_groups(files)
            fixture_paths = set().union(*fixture_groups) if fixture_groups else set()
            allocated = {(s.st_dev, s.st_ino): s.st_blocks * 512 for _, s in files}
            current = sum(allocated.values())
            freed = self.object.stat().st_blocks * 512
            code, report = evict_artifacts(
                self.target,
                current - freed,
                current,
                False,
                (self.endpoint,),
                epoch,
                retained_profiles=(self.profile,),
                selected_package_profiles=(self.profile,),
                library_alias_ownership=self.proof,
                selected_cache_ownership=self.proof.cache,
            )
            self.assertEqual(code, 0, report)
            selected = {self.target / path for path in report["candidate_paths"]}
            selected_names = [Path(path).name for path in report["candidate_paths"]]
            self.assertTrue(fixture_groups)
            self.assertTrue(any(group.issubset(selected) for group in fixture_groups))
            self.assertTrue(selected.issubset(fixture_paths), report["candidate_paths"])
            self.assertLess(
                selected_names.index("dep-graph.bin"),
                selected_names.index("query-cache.bin"),
            )
            self.assertLess(
                selected_names.index("query-cache.bin"),
                next(
                    index
                    for index, name in enumerate(selected_names)
                    if name.endswith(".o")
                ),
            )
            self.assertEqual(report["deleted_files"], len(selected))
            self.assertEqual(report["invalidated_profiles"], [])
            self.assertTrue(all(not path.exists() for path in selected))
            self.assertTrue(self.object.exists())
            self.assertTrue(
                all(
                    path.read_bytes() == content
                    for path, content in before.items()
                    if path not in selected
                )
            )
            self.proof.verify()

    def test_actual_llvm_archive_consumer_rejects_linked_and_unlinks_unconsumed_rlib(
        self,
    ) -> None:
        archive = next((self.profile / "deps").glob("libkatana_render_runtime-*.rlib"))
        symtab = self.run_tool(["xcrun", "dsymutil", "--symtab", str(self.endpoint)])
        self.assertIn(str(archive) + "(", symtab)
        consumed_proof = create_debug_object_ownership(
            self.target, self.run_tool, self.proof.verify, archives=True
        )
        self.assertIsNotNone(consumed_proof)
        if consumed_proof is None:
            self.fail("actual archive consumer proof is unavailable")
        files = _fingerprint_files(self.target, self.target.stat().st_dev)[0]
        self.assertEqual(
            consumed_proof.capture_archives(
                files, (self.endpoint,), (frozenset({archive}),)
            ),
            frozenset(),
        )
        self.assertIsNone(consumed_proof.snapshot)

        unconsumed = self.profile / "deps" / "libfixture-unconsumed.rlib"
        shutil.copyfile(archive, unconsumed)
        unconsumed_proof = create_debug_object_ownership(
            self.target, self.run_tool, self.proof.verify, archives=True
        )
        self.assertIsNotNone(unconsumed_proof)
        if unconsumed_proof is None:
            self.fail("actual archive consumer proof is unavailable")
        files = _fingerprint_files(self.target, self.target.stat().st_dev)[0]
        group = frozenset({unconsumed})
        self.assertEqual(
            unconsumed_proof.capture_archives(files, (self.endpoint,), (group,)), group
        )
        snapshot = unconsumed_proof.snapshot
        self.assertIsNotNone(snapshot)
        if snapshot is None:
            self.fail("actual unconsumed archive snapshot did not activate")
        self.assertIn(archive, dict(snapshot.retained))
        self.assertIn(unconsumed, dict(snapshot.archives))
        self.assertTrue(
            any(reference[1] == archive for reference in snapshot.archive_references)
        )
        unconsumed_proof.validate_selection(group)
        unconsumed.unlink()
        unconsumed_proof.record_owned_unlink(unconsumed)
        unconsumed_proof.verify()
        self.assertIn(unconsumed, unconsumed_proof.absent)
