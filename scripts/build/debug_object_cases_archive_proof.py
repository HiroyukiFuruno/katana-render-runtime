from __future__ import annotations

from pathlib import Path

from cargo_capacity_guard_debug_object_ownership import DebugObjectOwnership
from debug_object_cases_fixture import DebugObjectFixture, _symtab


class ArchiveEvidence(DebugObjectFixture):
    def test_capture_archives_rejects_invalid_archive_and_propagates_reader_failure(
        self,
    ) -> None:
        candidate = self.deps / "libthin.rlib"
        candidate.write_bytes(b"!<thin>\nmember")
        with self.assertRaisesRegex(RuntimeError, "not a full archive"):
            self.archive_proof().capture_archives(
                self.census(), (), (frozenset({candidate}),)
            )
        candidate.write_bytes(b"!<arch>\n")
        with self.assertRaisesRegex(RuntimeError, "member listing is invalid"):
            self.archive_proof(
                lambda argv: "" if argv[-2] == "-t" else _symtab()
            ).capture_archives(self.census(), (), (frozenset({candidate}),))
        candidate.write_bytes(self.archive.read_bytes())

        def failed_reader(argv: list[str]) -> str:
            if argv[-2] == "-t":
                raise RuntimeError("ar -t failed")
            return _symtab()

        with self.assertRaisesRegex(RuntimeError, "ar -t failed"):
            self.archive_proof(failed_reader).capture_archives(
                self.census(), (), (frozenset({candidate}),)
            )

    def test_capture_archives_tool_and_source_pins_are_verified(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "archive reader is unavailable"):
            self.proof().capture_archives(
                self.census(), (), (frozenset({self.archive}),)
            )
        source = self.root / "source-pin"
        source.write_bytes(b"stable")

        def check_source() -> None:
            if source.read_bytes() != b"stable":
                raise RuntimeError("source input changed")

        def query(argv: list[str]) -> str:
            return "member.o\n" if argv[-2] == "-t" else _symtab()

        proof = DebugObjectOwnership(
            self.target,
            self.tool_pin,
            query,
            check_source,
            archive_tool=self.archive_tool_pin,
        )
        candidate = self.deps / "libsource.rlib"
        candidate.write_bytes(self.archive.read_bytes())
        group = frozenset({candidate})
        proof.capture_archives(self.census(), (), (group,))
        source.write_bytes(b"changed")
        with self.assertRaisesRegex(RuntimeError, "source input changed"):
            proof.verify()

        proof = self.archive_proof()
        candidate = self.deps / "libtool-pin.rlib"
        candidate.write_bytes(self.archive.read_bytes())
        proof.capture_archives(self.census(), (), (frozenset({candidate}),))
        self.archive_tool.write_bytes(b"changed archive reader")
        with self.assertRaisesRegex(RuntimeError, "LLVM tool changed"):
            proof.verify()

    def test_capture_archives_pins_missing_archive_and_literal_pair(self) -> None:
        candidate = self.deps / "libunrelated.rlib"
        candidate.write_bytes(self.archive.read_bytes())
        missing = self.deps / "missing-consumer.a"
        literal = Path(f"{missing}(member.o)")

        def query(argv: list[str]) -> str:
            if argv[-2] == "-t":
                return "member.o\n"
            return _symtab(str(literal))

        proof = self.archive_proof(query)
        group = frozenset({candidate})
        self.assertEqual(proof.capture_archives(self.census(), (), (group,)), group)
        snapshot = proof.snapshot
        self.assertIsNotNone(snapshot)
        if snapshot is None:
            self.fail("archive snapshot did not activate")
        self.assertTrue({missing, literal}.issubset(snapshot.missing))
        self.assertIn(
            (self.endpoint, missing, "member.o", literal), snapshot.archive_references
        )
        missing.write_bytes(b"appeared")
        with self.assertRaisesRegex(RuntimeError, "previously missing input appeared"):
            proof.verify()

    def test_archive_snapshot_rejects_unexpected_namespace_entry(self) -> None:
        candidate = self.deps / "libnamespace.rlib"
        candidate.write_bytes(self.archive.read_bytes())
        proof = self.archive_proof()
        proof.capture_archives(self.census(), (), (frozenset({candidate}),))
        (self.deps / "unexpected-entry").write_bytes(b"namespace drift")
        with self.assertRaisesRegex(RuntimeError, "namespace changed"):
            proof.verify()
