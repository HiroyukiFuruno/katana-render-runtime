from __future__ import annotations


from cargo_capacity_guard_lock import ProfileLocks, _fingerprint_files, evict_artifacts
from debug_object_cases_llvm_fixture import ActualLLVMFixture


class LLVMInsufficientGoal(ActualLLVMFixture):
    def test_insufficient_goal_still_proves_unconsumed_objects_and_preserves_consumers(
        self,
    ) -> None:
        object_before = self.object.read_bytes()
        with ProfileLocks(self.target, self.proof.verify) as epoch:
            files = _fingerprint_files(self.target, self.target.stat().st_dev)[0]
            preserved = {p: p.read_bytes() for p, _ in files}
            allocated = {
                (value.st_dev, value.st_ino): value.st_blocks * 512
                for _, value in files
            }
            current = sum(allocated.values())
            # The goal requires reclaiming nearly the whole target; the protected
            # consumer and archive make that goal unreachable even with every safe
            # object and index selected, exercising true partial cleanup.
            needed = current - 1
            code, report = evict_artifacts(
                self.target,
                current - needed,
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
            self.assertLess(report["estimated_candidate_bytes"], needed)
            self.assertGreater(report["deleted_files"], 0)
            selected = {self.target / path for path in report["candidate_paths"]}
            self.assertTrue(selected)
            selected_objects = {path for path in selected if path.suffix == ".o"}
            self.assertTrue(selected_objects, report["candidate_paths"])
            self.assertTrue(
                all(
                    path.name in {"dep-graph.bin", "query-cache.bin"}
                    or path.suffix == ".o"
                    for path in selected
                )
            )
            self.assertTrue(
                all(
                    p.read_bytes() == content
                    for p, content in preserved.items()
                    if p not in selected
                )
            )
            self.assertIsNotNone(self.proof.debug_objects)
            debug = self.proof.debug_objects
            if debug is None or debug.snapshot is None:
                self.fail(
                    "debug consumer ownership proof did not run below the cleanup goal"
                )
            admitted_paths = {
                path for path, _ in (*debug.snapshot.objects, *debug.snapshot.indexes)
            }
            self.assertTrue(
                selected.issubset(admitted_paths), report["candidate_paths"]
            )
            proved_objects = {path for path, _ in debug.snapshot.objects}
            retained_consumers = {path for path, _ in debug.snapshot.retained}
            if self.object in selected:
                self.assertIn(self.object, proved_objects)
                self.assertNotIn(self.object, retained_consumers)
                self.assertIn(
                    str(self.object.relative_to(self.target)), report["candidate_paths"]
                )
                self.assertFalse(self.object.exists())
            else:
                self.assertEqual(self.object.read_bytes(), object_before)
            selected_groups = [
                frozenset(objects | indexes)
                for objects, indexes in debug.snapshot.groups
                if selected.intersection(objects)
            ]
            self.assertTrue(selected_groups)
            self.assertTrue(all(group.issubset(selected) for group in selected_groups))
            admitted_indexes = {path for path, _ in debug.snapshot.indexes}
            cache_only_indexes = {
                path
                for path, _ in files
                if path.name in {"dep-graph.bin", "query-cache.bin"}
                and path not in admitted_indexes
            }
            self.assertTrue(
                cache_only_indexes, "fixture must include cache-only sessions"
            )
            for path in cache_only_indexes:
                self.assertTrue(path.exists(), str(path.relative_to(self.target)))
                self.assertEqual(
                    path.read_bytes(),
                    preserved[path],
                    str(path.relative_to(self.target)),
                )
            archive = next(
                (self.profile / "deps").glob("libkatana_render_runtime-*.rlib")
            )
            self.assertTrue(selected_objects.issubset(proved_objects))
            self.assertIn(self.endpoint, retained_consumers)
            self.assertIn(archive, retained_consumers)
            self.assertNotIn(self.endpoint, selected)
            self.assertNotIn(archive, selected)
            self.assertTrue(all(not path.exists() for path in selected))
            self.proof.verify()
