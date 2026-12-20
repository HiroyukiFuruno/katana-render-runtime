from __future__ import annotations

from pathlib import Path

import cargo_capacity_guard_debug_object_ownership as debug_ownership
from cargo_capacity_guard_debug_object_ownership import debug_object_paths, macho_kind
from debug_object_cases_fixture import DebugObjectFixture, _symtab


class MachOParsing(DebugObjectFixture):
    def test_macho_kind_distinguishes_object_endpoint_and_non_macho(self) -> None:
        self.assertEqual(macho_kind(self.object), 1)
        self.assertEqual(macho_kind(self.endpoint), 2)
        text = self.root / "text"
        text.write_bytes(b"plain")
        self.assertIsNone(macho_kind(text))

    def test_debug_paths_accept_exact_n_oso_and_ignore_archive_members(self) -> None:
        direct = self.root / "direct.o"
        archive = self.root / "libx.rlib(member.o)"
        result = debug_object_paths(_symtab(str(direct), str(archive)))
        self.assertEqual(result, frozenset({direct}))

    def test_debug_paths_preserve_archive_member_literal(self) -> None:
        archive = self.deps / "libx.rlib"
        direct, archives = debug_ownership._debug_paths(_symtab(f"{archive}(member.o)"))
        self.assertEqual(direct, frozenset())
        self.assertEqual(
            archives, frozenset({(archive, "member.o", Path(f"{archive}(member.o)"))})
        )

    def test_debug_paths_reject_bad_framing_records_and_noncanonical_paths(
        self,
    ) -> None:
        cases = (
            "bad\n",
            "----------------------------------------------------------------------\nSymbol table for:\n[ 1] 0 66 (N_OSO) malformed\n",
            "----------------------------------------------------------------------\nSymbol table for:\n[ 1] 0 66 N_OSO malformed\n",
            _symtab("relative.o"),
            _symtab(str(self.root / ".." / self.root.name / "x.o")),
        )
        for raw in cases:
            with self.subTest(raw=raw), self.assertRaises(RuntimeError):
                debug_object_paths(raw)

    def test_debug_paths_reject_unsupported_universal_macho(self) -> None:
        universal = self.root / "universal"
        universal.write_bytes(b"\xca\xfe\xba\xbe" + b"\0" * 12)
        with self.assertRaisesRegex(RuntimeError, "universal"):
            macho_kind(universal)
