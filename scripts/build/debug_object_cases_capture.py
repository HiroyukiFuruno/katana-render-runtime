from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import patch

import cargo_capacity_guard_debug_object_ownership as debug_ownership
from debug_object_cases_fixture import DebugObjectFixture, _macho, _symtab


class ObjectCapture(DebugObjectFixture):
    def test_capture_admits_only_unconsumed_single_link_objects(self) -> None:
        consumed = self.root / "consumed.o"
        consumed.write_bytes(_macho(1))

        def query(argv: list[str]) -> str:
            return _symtab(str(consumed))

        proof = self.proof(query)
        with patch.object(proof, "query", query):
            eligible = self.capture(proof, (self.endpoint, self.archive))
        self.assertEqual(eligible, frozenset({self.object, self.protected}))
        stale_files = self.census()
        os.link(self.object, self.deps / "outside.o")
        proof = self.proof()
        with self.assertRaisesRegex(RuntimeError, "input census"):
            proof.capture(stale_files, (), frozenset({self.object, self.protected}))

    def test_capture_rejects_replaying_an_existing_consumer_snapshot(self) -> None:
        proof = self.proof()
        self.capture(proof)
        with self.assertRaisesRegex(RuntimeError, "snapshot cannot be replayed"):
            self.capture(proof)

    def test_capture_reads_closed_inode_once_and_preserves_every_alias(self) -> None:
        alias = self.deps / "libconsumer-alias.dylib"
        os.link(self.endpoint, alias)
        external_archive = self.root / "libexternal.a"
        external_archive.write_bytes(b"!<arch>\nmember")
        queries: list[Path] = []

        def query(argv: list[str]) -> str:
            queries.append(Path(argv[-1]))
            return _symtab(f"{external_archive}(member.o)")

        files = self.census()
        expected_reads = len({(s.st_dev, s.st_ino) for _, s in files}) + 1
        proof = self.proof(query)
        with patch.object(
            debug_ownership, "_header", wraps=debug_ownership._header
        ) as read:
            self.assertEqual(
                self.capture(proof), frozenset({self.object, self.protected})
            )
        self.assertEqual(read.call_count, expected_reads)
        self.assertTrue(all(call.args[1] == 16 for call in read.call_args_list))
        self.assertEqual(set(queries), {alias, self.endpoint})
        self.assertIsNotNone(proof.snapshot)
        if proof.snapshot is None:
            self.fail("finite proof did not activate")
        retained = dict(proof.snapshot.retained)
        self.assertTrue({alias, self.endpoint, external_archive}.issubset(retained))
        alias.write_bytes(_macho(2) + b"changed")
        with self.assertRaisesRegex(RuntimeError, "retained input"):
            proof.verify()

    def test_capture_rejects_same_inode_drift_before_alias_reuse(self) -> None:
        first = self.deps / "aaa-alias"
        second = self.deps / "aab-alias"
        first.write_bytes(b"not native")
        os.link(first, second)
        classify = debug_ownership._macho_kind

        def mutate(header: bytes) -> int | None:
            result = classify(header)
            first.write_bytes(b"new consumer contents")
            return result

        with (
            patch.object(debug_ownership, "_macho_kind", side_effect=mutate),
            self.assertRaisesRegex(RuntimeError, "input changed while reading"),
        ):
            self.capture(self.proof())

    def test_capture_does_not_share_inode_headers_for_unclosed_external_aliases(
        self,
    ) -> None:
        external = self.root / "external-consumer"
        os.link(self.endpoint, external)
        with patch.object(
            debug_ownership, "_header", wraps=debug_ownership._header
        ) as read:
            self.capture(self.proof(), (external,))
        endpoint_reads = [
            call.args[0]
            for call in read.call_args_list
            if call.args[0] in {self.endpoint, external}
        ]
        self.assertEqual(set(endpoint_reads), {self.endpoint, external})
        self.assertEqual(len(endpoint_reads), 2)

    def test_snapshot_allows_admitted_deletion_but_rejects_reappearance(self) -> None:
        proof = self.proof()
        self.capture(proof)
        proof.validate_selection(frozenset({self.object}))
        self.object.unlink()
        proof.record_owned_unlink(self.object)
        proof.verify()
        self.object.write_bytes(_macho(1))
        with self.assertRaisesRegex(RuntimeError, "reappeared"):
            proof.verify()
