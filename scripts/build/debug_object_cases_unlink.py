from __future__ import annotations

import os
from pathlib import Path

from cargo_capacity_guard_build_script_ownership import file_stamp
from debug_object_cases_fixture import DebugObjectFixture, _macho, _symtab


class OwnedUnlink(DebugObjectFixture):
    def test_capture_rejects_open_or_nonidentical_object_groups_and_missing_index(
        self,
    ) -> None:
        objects, indexes, groups = self.closed_alias_group()
        external_alias = self.root / "external-alias.o"
        os.link(self.group_object, external_alias)
        with self.assertRaisesRegex(RuntimeError, "alias closure"):
            self.capture(self.proof(), candidates=objects, groups=groups)

        external_alias.unlink()
        proof = self.proof()
        mismatched = ((frozenset({self.group_object, self.endpoint}), indexes),)
        with self.assertRaisesRegex(RuntimeError, "identity differs"):
            self.capture(proof, candidates=objects | {self.endpoint}, groups=mismatched)

        proof = self.proof()
        missing_index = ((objects, frozenset({next(iter(indexes))})),)
        with self.assertRaisesRegex(RuntimeError, "index closure differs"):
            self.capture(proof, candidates=objects, groups=missing_index)

    def test_capture_rejects_protected_or_directly_consumed_alias_as_whole_group(
        self,
    ) -> None:
        objects, indexes, groups = self.closed_alias_group()
        alias = next(iter(objects - {self.group_object}))
        proof = self.proof()
        self.assertEqual(
            self.capture(proof, references=(alias,), candidates=objects, groups=groups),
            frozenset(),
        )
        self.assertIsNone(proof.snapshot)

        for consumed in objects:

            def query(_: list[str], consumed: Path = consumed) -> str:
                return _symtab(str(consumed))

            proof = self.proof(query)
            with self.subTest(consumed=consumed):
                self.assertEqual(
                    self.capture(proof, candidates=objects, groups=groups), frozenset()
                )
                self.assertIsNone(proof.snapshot)

    def test_owned_unlink_rejects_unselected_or_unrecorded_absence(self) -> None:
        proof, _objects, _indexes, alias = self.selected_alias_group()
        with self.assertRaisesRegex(RuntimeError, "outside exact selected ownership"):
            proof.record_owned_unlink(self.work_product)

        self.group_object.unlink()
        with self.assertRaisesRegex(
            RuntimeError, "admitted object changed or reappeared"
        ):
            proof.verify()
        proof.record_owned_unlink(self.group_object, file_stamp(alias.lstat()))
        proof.verify()

    def test_owned_unlink_detects_external_link_drift(self) -> None:
        proof, _objects, _indexes, alias = self.selected_alias_group()
        self.record_first_owned_unlink(proof, alias)
        external = self.root / "external-after-owned-unlink.o"
        os.link(alias, external)
        with self.assertRaisesRegex(
            RuntimeError, "retained input changed|admitted object changed"
        ):
            proof.verify()
        external.unlink()

    def test_owned_unlink_detects_ctime_drift_after_record(self) -> None:
        proof, _objects, _indexes, alias = self.selected_alias_group()
        self.record_first_owned_unlink(proof, alias)
        external = self.root / "temporary-ctime-alias.o"
        os.link(alias, external)
        external.unlink()
        with self.assertRaisesRegex(
            RuntimeError, "admitted object changed or reappeared"
        ):
            proof.verify()

    def test_owned_unlink_rejects_transition_ctime_drift_before_record(self) -> None:
        proof, _objects, _indexes, alias = self.selected_alias_group()
        self.group_object.unlink()
        transition = file_stamp(alias.lstat())
        external = self.root / "transition-race-alias.o"
        os.link(alias, external)
        external.unlink()
        with self.assertRaisesRegex(RuntimeError, "alias changed after owned unlink"):
            proof.record_owned_unlink(self.group_object, transition)

    def test_owned_unlink_detects_replacement_drift(self) -> None:
        proof, _objects, _indexes, alias = self.selected_alias_group()
        self.record_first_owned_unlink(proof, alias)
        alias.unlink()
        alias.write_bytes(_macho(1))
        with self.assertRaisesRegex(
            RuntimeError, "admitted object changed or reappeared"
        ):
            proof.verify()

    def test_owned_unlink_detects_tool_drift(self) -> None:
        proof, _objects, _indexes, alias = self.selected_alias_group()
        self.record_first_owned_unlink(proof, alias)
        self.tool.write_bytes(b"changed tool")
        with self.assertRaisesRegex(RuntimeError, "LLVM tool changed"):
            proof.verify()

    def test_owned_unlink_detects_source_pin_drift(self) -> None:
        proof, _objects, _indexes, alias = self.selected_alias_group()
        self.record_first_owned_unlink(proof, alias)
        proof.input_check = lambda: (_ for _ in ()).throw(
            RuntimeError("source pin changed")
        )
        with self.assertRaisesRegex(RuntimeError, "source pin changed"):
            proof.verify()
