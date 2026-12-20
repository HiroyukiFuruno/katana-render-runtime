from __future__ import annotations

import shutil

from cargo_capacity_guard_lock import ProfileLocks, _fingerprint_files, evict_artifacts
from debug_object_cases_llvm_fixture import ActualLLVMFixture


class LLVMMissingArchive(ActualLLVMFixture):
    def test_actual_llvm_missing_archive_pins_both_absences_during_finite_transaction(
        self,
    ) -> None:
        archive = self.profile / "retired-consumer.a"
        shutil.copyfile(
            next((self.profile / "deps").glob("libkatana_render_runtime-*.rlib")),
            archive,
        )
        endpoint = self.profile / "retired_consumer"
        self.run_tool(
            [
                "xcrun",
                "clang",
                "-g",
                str(self.root / "main.o"),
                str(archive),
                "-o",
                str(endpoint),
            ]
        )
        symtab = self.run_tool(["xcrun", "dsymutil", "--symtab", str(endpoint)])
        self.assertIn(str(archive) + "(", symtab)
        archive.unlink()
        with ProfileLocks(self.target, self.proof.verify) as epoch:
            files = _fingerprint_files(self.target, self.target.stat().st_dev)[0]
            preserved = {p: p.read_bytes() for p, _ in files}
            fixture_groups = self.fixture_object_index_groups(files)
            fixture_paths = set().union(*fixture_groups) if fixture_groups else set()
            current = sum(
                {(s.st_dev, s.st_ino): s.st_blocks * 512 for _, s in files}.values()
            )
            needed = self.object.stat().st_blocks * 512
            code, report = evict_artifacts(
                self.target,
                current - needed,
                current,
                False,
                (self.endpoint, endpoint),
                epoch,
                retained_profiles=(self.profile,),
                selected_package_profiles=(self.profile,),
                library_alias_ownership=self.proof,
                selected_cache_ownership=self.proof.cache,
            )
            self.assertEqual(code, 0)
            selected = {self.target / path for path in report["candidate_paths"]}
            self.assertTrue(fixture_groups)
            self.assertTrue(any(group.issubset(selected) for group in fixture_groups))
            self.assertTrue(selected.issubset(fixture_paths), report["candidate_paths"])
            self.assertEqual(report["deleted_files"], len(selected))
            self.assertEqual(report["invalidated_profiles"], [])
            self.assertTrue(any(path.suffix == ".o" for path in selected))
            self.assertTrue(all(not path.exists() for path in selected))
            self.assertTrue(
                all(
                    p.read_bytes() == data
                    for p, data in preserved.items()
                    if p not in selected
                )
            )
            debug = self.proof.debug_objects
            self.assertIsNotNone(debug)
            if debug is None or debug.snapshot is None:
                self.fail("finite missing-archive proof did not activate")
            self.assertIn(archive, debug.snapshot.missing)
            self.assertTrue(
                any(
                    str(p).startswith(str(archive) + "(")
                    for p in debug.snapshot.missing
                )
            )
