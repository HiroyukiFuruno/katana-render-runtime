from __future__ import annotations

from pathlib import Path
import sys
from collections.abc import MutableMapping
from types import FrameType
from typing import cast

from cargo_capacity_guard_build_script_ownership import file_stamp
from debug_object_cases_fixture import DebugObjectFixture


class AliasIndex(DebugObjectFixture):
    def test_closed_alias_group_requires_exact_indexes_and_owned_unlink_records(
        self,
    ) -> None:
        objects, indexes, groups = self.closed_alias_group()
        proof = self.proof()
        self.assertEqual(
            self.capture(proof, candidates=objects, groups=groups), objects
        )
        expected_aliases: dict[tuple[int, int], set[Path]] = {}
        for path, stamp in proof.expected.items():
            expected_aliases.setdefault(stamp[:2], set()).add(path)
        self.assertEqual(
            proof.expected_aliases,
            {inode: frozenset(paths) for inode, paths in expected_aliases.items()},
        )
        with self.assertRaisesRegex(RuntimeError, "complete object/index groups"):
            proof.validate_selection(objects)
        with self.assertRaisesRegex(RuntimeError, "complete object/index groups"):
            proof.validate_selection(frozenset({self.group_object}) | indexes)
        with self.assertRaisesRegex(
            RuntimeError, "object-only selection and its exact indexes"
        ):
            proof.validate_selection(objects | indexes | {self.work_product})
        selected = objects | indexes
        proof.validate_selection(selected)
        for path in (self.group_object, next(iter(objects - {self.group_object}))):
            path.unlink()
            remaining_aliases = [
                alias for alias in objects if alias != path and alias.exists()
            ]
            transition = (
                file_stamp(remaining_aliases[0].lstat()) if remaining_aliases else None
            )
            proof.record_owned_unlink(path, transition)
            proof.verify()
        for path in indexes:
            path.unlink()
            proof.record_owned_unlink(path)
            proof.verify()

    def test_inode_alias_index_is_immutable_and_rejects_stale_expected_alias(
        self,
    ) -> None:
        proof, objects, _indexes, alias = self.selected_alias_group()
        inode = proof.expected[self.group_object][:2]
        self.assertEqual(proof.expected_aliases[inode], objects)
        with self.assertRaises(TypeError):
            cast(
                MutableMapping[tuple[int, int], frozenset[Path]], proof.expected_aliases
            )[inode] = frozenset()

        self.group_object.unlink()
        alias_stamp = proof.expected[alias]
        proof.expected[alias] = (alias_stamp[0], alias_stamp[1] + 1, *alias_stamp[2:])
        with self.assertRaisesRegex(
            RuntimeError, "alias index differs from expected ownership"
        ):
            proof.record_owned_unlink(self.group_object, file_stamp(alias.lstat()))

    def test_inode_alias_index_keeps_absent_paths_across_valid_transitions(
        self,
    ) -> None:
        proof, objects, _indexes, alias = self.selected_alias_group()
        inode = proof.expected[self.group_object][:2]
        original_aliases = proof.expected_aliases
        expected_paths = frozenset(proof.expected)
        self.record_first_owned_unlink(proof, alias)
        self.assertEqual(original_aliases[inode], objects)
        self.assertEqual(proof.expected_aliases, original_aliases)
        self.assertEqual(frozenset(proof.expected), expected_paths)
        self.assertIn(self.group_object, proof.absent)

        alias.unlink()
        proof.record_owned_unlink(alias)
        proof.verify()
        self.assertEqual(proof.expected_aliases, original_aliases)
        self.assertTrue(objects.issubset(proof.absent))

    def test_absent_parent_index_keeps_same_names_separate_across_sessions(
        self,
    ) -> None:
        first_objects, first_indexes, first_groups = self.closed_alias_group()
        second_objects, second_indexes, second_groups = self.closed_alias_group()
        proof = self.proof()
        objects = first_objects | second_objects
        indexes = first_indexes | second_indexes
        groups = first_groups + second_groups
        self.assertEqual(
            self.capture(proof, candidates=objects, groups=groups), objects
        )
        proof.validate_selection(objects | indexes)
        object_paths = [
            next(path for path in object_group if path.name == "libconsumer.foo.o")
            for object_group, _ in groups
        ]
        self.assertEqual(len(object_paths), 2)
        self.assertEqual(object_paths[0].name, object_paths[1].name)
        self.assertNotEqual(object_paths[0].parent, object_paths[1].parent)

        def verify_linear_absent_parent_checks() -> None:
            parent_lookups = 0
            previous_profile = sys.getprofile()

            def count_absent_parents(frame: FrameType, event: str, arg: object) -> None:
                nonlocal parent_lookups
                if (
                    event == "call"
                    and frame.f_code.co_name == "parent"
                    and frame.f_locals.get("self") in proof.absent
                ):
                    parent_lookups += 1

            sys.setprofile(count_absent_parents)
            try:
                proof.verify()
            finally:
                sys.setprofile(previous_profile)
            self.assertLessEqual(parent_lookups, len(proof.absent))

        verify_linear_absent_parent_checks()
        for object_path in object_paths:
            alias = next(
                path
                for path in objects
                if path.parent == object_path.parent and path != object_path
            )
            object_path.unlink()
            proof.record_owned_unlink(object_path, file_stamp(alias.lstat()))
            verify_linear_absent_parent_checks()

        unexpected = object_paths[0].parent / "unexpected-entry"
        unexpected.write_bytes(b"namespace drift")
        with self.assertRaisesRegex(RuntimeError, "namespace changed"):
            proof.verify()
