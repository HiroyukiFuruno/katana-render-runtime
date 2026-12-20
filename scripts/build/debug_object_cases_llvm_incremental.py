from __future__ import annotations

import os
import json

from cargo_capacity_guard_library_alias_ownership import create_library_alias_ownership
from cargo_capacity_guard_lock import ProfileLocks, _fingerprint_files, _rust_session_lock_name, evict_artifacts
from debug_object_cases_llvm_fixture import ActualLLVMFixture


class LLVMIncrementalAliases(ActualLLVMFixture):
    def test_actual_llvm_incremental_alias_group_uses_index_first_owned_purge(
        self,
    ) -> None:
        source = self.root / "crates/katana-render-runtime/src/lib.rs"
        source.write_text(
            '#[no_mangle]\npub extern "C" fn fixture_export() -> i32 {43}\n'
        )
        # 2回目のビルド中だけ旧セッションを使用中にし、rustc の自動回収から守る。
        import fcntl

        initial_sessions = list((self.profile / "incremental").glob("katana_render_runtime-*/s-*-*-*"))
        self.assertEqual(len(initial_sessions), 1)
        session = initial_sessions[0]
        lock_name = _rust_session_lock_name(session.name)
        if lock_name is None:
            self.fail("invalid rustc incremental session name")
        with (session.parent / lock_name).open("rb") as lock:
            fcntl.lockf(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
            self.run_tool([str(self.cargo), "build", "--workspace", "--offline"])
        metadata: object = json.loads(
            self.run_tool(
                [
                    str(self.cargo),
                    "metadata",
                    "--offline",
                    "--locked",
                    "--format-version",
                    "1",
                ]
            )
        )
        if not isinstance(metadata, dict):
            self.fail("fixture metadata is not an object after the second Cargo build")
        self.proof = create_library_alias_ownership(
            self.root,
            self.target,
            metadata,
            str(self.cargo),
            self.root / "logs",
            legacy_llvm_diagnostic=True,
        )
        flags = self.proof.different_flags
        self.assertIsNotNone(flags)
        if flags is None:
            self.fail("fixture has no compiler-output ownership")
        anchors = {
            path: anchor
            for path, anchor in flags.standalone_objects.items()
            if anchor.crate == "katana_render_runtime" and path.exists()
        }
        incremental = [
            path
            for path in flags.cargo_selected
            if path.suffix == ".o"
            and path.parent.parent.parent.name == "incremental"
            and path.parent.parent.name.startswith("katana_render_runtime-")
        ]
        sessions = {path.parent for path in incremental}
        latest = max((session.name for session in sessions), default="")
        old_objects = [path for path in incremental if path.parent.name < latest]
        self.assertTrue(
            old_objects,
            "second Cargo build did not retain a finalized incremental object session",
        )
        alias_pairs = [
            (anchor, obj)
            for anchor in anchors
            for obj in old_objects
            if (anchor.stat().st_dev, anchor.stat().st_ino)
            == (obj.stat().st_dev, obj.stat().st_ino)
        ]
        self.assertTrue(
            alias_pairs,
            "fixture has no actual Cargo/LLVM deps-to-incremental hardlink group",
        )
        anchor_path, object_path = min(alias_pairs)
        self.assertGreaterEqual(object_path.stat().st_nlink, 2)
        os.utime(anchor_path, ns=(1, 1))

        with ProfileLocks(self.target, self.proof.verify) as epoch:
            files = _fingerprint_files(self.target, self.target.stat().st_dev)[0]
            before = {path: path.read_bytes() for path, _ in files}
            allocated = {
                (value.st_dev, value.st_ino): value.st_blocks * 512
                for _, value in files
            }
            current = sum(allocated.values())
            needed = anchor_path.stat().st_blocks * 512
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
            selected = [self.target / path for path in report["candidate_paths"]]
            selected_names = [path.name for path in selected]
            dep_graph = selected_names.index("dep-graph.bin")
            query_cache = selected_names.index("query-cache.bin")
            self.assertTrue(
                any(path.suffix == ".o" for path in selected), report["candidate_paths"]
            )
            first_object = next(
                index for index, path in enumerate(selected) if path.suffix == ".o"
            )
            self.assertLess(dep_graph, query_cache)
            self.assertLess(query_cache, first_object)
            self.assertIn(object_path, selected)
            self.assertIn(anchor_path, selected)
            self.assertGreaterEqual(report["deleted_files"], 4)
            self.assertTrue(all(not path.exists() for path in selected))
            for path, content in before.items():
                if path not in selected:
                    self.assertEqual(
                        path.read_bytes(), content, str(path.relative_to(self.target))
                    )
            self.assertTrue(self.endpoint.exists())
            self.proof.verify()
        source.write_text(
            '#[no_mangle]\npub extern "C" fn fixture_export() -> i32 {44}\n'
        )
        self.run_tool([str(self.cargo), "build", "--workspace", "--offline"])
