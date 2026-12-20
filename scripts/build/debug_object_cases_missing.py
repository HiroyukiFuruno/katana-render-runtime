from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import patch

import cargo_capacity_guard_debug_object_ownership as debug_ownership
from cargo_capacity_guard_debug_object_ownership import debug_object_paths
from debug_object_cases_fixture import DebugObjectFixture, _macho, _symtab


class MissingReferences(DebugObjectFixture):
    def test_external_thin_archive_and_dangling_alias_fail_closed(self) -> None:
        thin = self.root / "external.a"
        thin.write_bytes(b"!<thin>\n")
        proof = self.proof(lambda _: _symtab(str(thin) + "(member.o)"))
        with self.assertRaisesRegex(RuntimeError, "not a full archive"):
            self.capture(proof)
        alias = self.root / "alias.o"
        alias.symlink_to(self.root / "missing.o")
        with self.assertRaisesRegex(RuntimeError, "untracked alias"):
            debug_object_paths(_symtab(str(alias)))

    def test_insufficient_objects_do_not_activate_or_admit_partial_cleanup(
        self,
    ) -> None:
        proof = self.proof()
        with patch.object(
            debug_ownership,
            "_header",
            side_effect=AssertionError("unneeded header read"),
        ):
            result = proof.capture(
                self.census(),
                (),
                frozenset({self.object}),
                needed_bytes=self.object.stat().st_blocks * 512 + 1,
            )
        self.assertEqual(result, frozenset())
        self.assertIsNone(proof.snapshot)
        proof.validate_selection(frozenset({self.work_product}))
        self.assertTrue(self.object.exists())

    def test_missing_target_archive_and_literal_are_pinned_against_reappearance(
        self,
    ) -> None:
        archive = self.deps / "missing.a"
        literal = self.deps / "missing.a(member.o)"
        for revived in (archive, literal):
            proof = self.proof(lambda _: _symtab(str(literal)))
            self.capture(proof)
            self.assertIsNotNone(proof.snapshot)
            if proof.snapshot is None:
                self.fail("finite proof did not activate")
            self.assertTrue({archive, literal}.issubset(proof.snapshot.missing))
            revived.write_bytes(_macho(1))
            with self.assertRaisesRegex(
                RuntimeError, "previously missing input appeared"
            ):
                proof.verify()
            revived.unlink()

    def test_missing_archive_rejects_existing_or_symlink_literal_fallback(self) -> None:
        literal = self.deps / "missing.a(member.o)"
        literal.write_bytes(_macho(1))
        with self.assertRaisesRegex(RuntimeError, "literal fallback exists"):
            self.capture(self.proof(lambda _: _symtab(str(literal))))
        literal.unlink()
        literal.symlink_to(self.object)
        with self.assertRaises(RuntimeError):
            self.capture(self.proof(lambda _: _symtab(str(literal))))

    def test_missing_external_archive_and_permission_errors_fail_closed(self) -> None:
        literal = self.root / "missing.a(member.o)"
        with self.assertRaisesRegex(RuntimeError, "missing archive is outside target"):
            self.capture(self.proof(lambda _: _symtab(str(literal))))
        archive = self.deps / "missing.a"
        literal = self.deps / "missing.a(member.o)"
        lstat = Path.lstat

        def denied(path: Path) -> os.stat_result:
            if path == archive:
                raise PermissionError("archive unreadable")
            return lstat(path)

        with patch.object(Path, "lstat", denied), self.assertRaises(PermissionError):
            self.capture(self.proof(lambda _: _symtab(str(literal))))

    def test_missing_archive_noncanonical_literal_fallback_fails_closed(self) -> None:
        literal = str(self.deps / "missing.a") + "(member/../../outside.o)"
        with self.assertRaisesRegex(RuntimeError, "literal is not canonical"):
            self.capture(self.proof(lambda _: _symtab(literal)))
