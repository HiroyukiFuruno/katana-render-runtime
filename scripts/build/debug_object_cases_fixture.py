from __future__ import annotations

import os
from pathlib import Path
import tempfile
import unittest
from collections.abc import Callable, Sequence

from cargo_capacity_guard_build_script_ownership import file_stamp, source_pin
from cargo_capacity_guard_debug_object_ownership import DebugObjectOwnership
from cargo_capacity_guard_lock import _fingerprint_files


def _macho(cputype: int) -> bytes:
    return b"\xcf\xfa\xed\xfe" + b"\0" * 8 + cputype.to_bytes(4, "little")


def _symtab(*paths: str) -> str:
    rows = [
        "----------------------------------------------------------------------\nSymbol table for:"
    ]
    rows.extend(
        f"[ {index}]	00000000 66 (N_OSO) 00000000 00000000 00000000 '{path}'"
        for index, path in enumerate(paths)
    )
    return "\n".join(rows) + "\n"


class DebugObjectFixture(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.target = self.root / "target"
        self.deps = self.target / "debug" / "deps"
        self.incremental = self.target / "debug" / "incremental" / "unit"
        self.deps.mkdir(parents=True)
        self.incremental.mkdir(parents=True)
        self.tool = self.root / "dsymutil"
        self.tool.write_bytes(b"tool")
        self.tool_pin = source_pin(self.tool)
        self.archive_tool = self.root / "ar"
        self.archive_tool.write_bytes(b"archive reader")
        self.archive_tool_pin = source_pin(self.archive_tool)
        self.endpoint = self.deps / "libconsumer.dylib"
        self.endpoint.write_bytes(_macho(2))
        self.object = self.deps / "libconsumer.foo.o"
        self.object.write_bytes(_macho(1))
        self.archive = self.deps / "libconsumer.rlib"
        self.archive.write_bytes(b"!<arch>\narchive")
        self.work_product = self.incremental / "work-products.bin"
        self.work_product.write_bytes(b"work product")
        self.protected = self.deps / "protected.o"
        self.protected.write_bytes(_macho(1))
        self.group_number = 0

    def census(self) -> list[tuple[Path, os.stat_result]]:
        return _fingerprint_files(self.target, self.target.stat().st_dev)[0]

    def proof(
        self, query: Callable[[list[str]], str] | None = None
    ) -> DebugObjectOwnership:
        return DebugObjectOwnership(
            self.target, self.tool_pin, query or (lambda _: _symtab()), lambda: None
        )

    def archive_proof(
        self, query: Callable[[list[str]], str] | None = None
    ) -> DebugObjectOwnership:
        def run(argv: list[str]) -> str:
            if len(argv) >= 2 and argv[-2] == "-t":
                return "member.o\n"
            return _symtab()

        return DebugObjectOwnership(
            self.target,
            self.tool_pin,
            query or run,
            lambda: None,
            archive_tool=self.archive_tool_pin,
        )

    def capture(
        self,
        proof: DebugObjectOwnership,
        references: Sequence[Path] = (),
        candidates: frozenset[Path] | None = None,
        groups: Sequence[tuple[frozenset[Path], frozenset[Path]]] = (),
    ) -> frozenset[Path]:
        files = self.census()
        selected = (
            candidates
            if candidates is not None
            else frozenset({self.object, self.protected})
        )
        return proof.capture(files, references, selected, groups=groups)

    def closed_alias_group(
        self,
    ) -> tuple[
        frozenset[Path],
        frozenset[Path],
        tuple[tuple[frozenset[Path], frozenset[Path]], ...],
    ]:
        group_number = self.group_number
        self.group_number += 1
        session = self.incremental / f"group-{group_number}"
        session.mkdir()
        self.group_object = session / "libconsumer.foo.o"
        self.group_object.write_bytes(_macho(1))
        alias = session / "libconsumer-alias.foo.o"
        os.link(self.group_object, alias)
        dep_graph = session / "dep-graph.bin"
        query_cache = session / "query-cache.bin"
        dep_graph.write_bytes(b"dependency graph")
        query_cache.write_bytes(b"query cache")
        objects = frozenset({self.group_object, alias})
        indexes = frozenset({dep_graph, query_cache})
        return objects, indexes, ((objects, indexes),)

    def selected_alias_group(
        self,
    ) -> tuple[DebugObjectOwnership, frozenset[Path], frozenset[Path], Path]:
        objects, indexes, groups = self.closed_alias_group()
        proof = self.proof()
        self.capture(proof, candidates=objects, groups=groups)
        proof.validate_selection(objects | indexes)
        alias = next(iter(objects - {self.group_object}))
        return proof, objects, indexes, alias

    def record_first_owned_unlink(
        self, proof: DebugObjectOwnership, alias: Path
    ) -> None:
        self.group_object.unlink()
        proof.record_owned_unlink(self.group_object, file_stamp(alias.lstat()))
        proof.verify()
