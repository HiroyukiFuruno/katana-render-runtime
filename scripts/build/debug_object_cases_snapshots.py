from __future__ import annotations


from debug_object_cases_fixture import DebugObjectFixture, _macho


class SnapshotVerification(DebugObjectFixture):
    def test_snapshot_pins_endpoint_archive_incremental_and_namespace(self) -> None:
        proof = self.proof()
        self.capture(proof, (self.endpoint, self.archive, self.work_product))
        for path in (self.endpoint, self.archive, self.work_product):
            original = path.read_bytes()
            path.write_bytes(original + b"changed")
            with (
                self.subTest(path=path),
                self.assertRaisesRegex(RuntimeError, "retained input"),
            ):
                proof.verify()
            path.write_bytes(original)
        proof = self.proof()
        self.capture(proof, (self.endpoint, self.archive, self.work_product))
        (self.deps / "new.o").write_bytes(_macho(1))
        with self.assertRaisesRegex(RuntimeError, "namespace"):
            proof.verify()

    def test_snapshot_rejects_symlink_and_hardlink_changes_to_retained_input(
        self,
    ) -> None:
        proof = self.proof()
        self.capture(proof, (self.endpoint,))
        replacement = self.root / "replacement"
        replacement.write_bytes(self.endpoint.read_bytes())
        self.endpoint.unlink()
        self.endpoint.symlink_to(replacement)
        with self.assertRaisesRegex(RuntimeError, "retained input"):
            proof.verify()

    def test_capture_rejects_query_error(self) -> None:
        proof = self.proof(
            lambda _: (_ for _ in ()).throw(RuntimeError("LLVM query failed"))
        )
        with self.assertRaisesRegex(RuntimeError, "LLVM query failed"):
            self.capture(proof, (self.endpoint,))

    def test_non_native_file_and_external_object_changes_are_pinned(self) -> None:
        unknown = self.deps / "unknown"
        unknown.write_bytes(b"not native")
        external = self.root / "external.o"
        external.write_bytes(_macho(1))
        proof = self.proof()
        self.capture(proof, (external,))
        unknown.write_bytes(_macho(2))
        with self.assertRaisesRegex(RuntimeError, "retained input"):
            proof.verify()
        proof = self.proof()
        self.capture(proof, (external,))
        external.write_bytes(_macho(1) + b"changed")
        with self.assertRaisesRegex(RuntimeError, "retained input"):
            proof.verify()

    def test_mixed_index_selection_rejects_before_any_unlink(self) -> None:
        proof = self.proof()
        self.capture(proof)
        with self.assertRaisesRegex(RuntimeError, "object-only selection"):
            proof.validate_selection(frozenset({self.object, self.work_product}))
        self.assertTrue(self.object.exists())
        self.assertTrue(self.work_product.exists())
