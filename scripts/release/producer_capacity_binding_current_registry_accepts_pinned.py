from __future__ import annotations

import os
import shutil
from pathlib import Path
from unittest.mock import patch
from collections.abc import Sequence
import produce_html_performance_evidence as typed_producer
import html_performance_reference as reference
import html_performance_source_materialization as source_materialization
import verify_html_performance_evidence as gate
from producer_capacity_binding_unit_tests_fixture import CapacityBindingUnitTestsFixture


class CapacityBindingUnitTestsCurrentRegistryAcceptsPinnedCases(CapacityBindingUnitTestsFixture):
    def test_current_registry_accepts_pinned_positive_counts_and_rejects_invalid_identities(self) -> None:
        additional_references = [self.extra_reference]
        for index in range(41, 44):
            path = self.root / f"ref-{index}"
            path.write_bytes(str(index).encode())
            info = path.stat()
            additional_references.append({"path": str(path), "sha256": gate.sha256(path),
                                          "size": info.st_size, "dev": info.st_dev,
                                          "ino": info.st_ino, "mode": info.st_mode})
        for label, references in (
            ("one bound reference", self.references[:1]),
            ("40 references", self.references),
            ("41 references", [*self.references, additional_references[0]]),
            ("44 references", [*self.references, *additional_references]),
        ):
            with self.subTest(case=label):
                self.write_registry(references)
                self.rebind()
                binding = self.binding()
                self.assertEqual(len(binding.references), len(references))
        self.write_registry(self.references)
        self.rebind()
        cases: list[tuple[str, list[dict[str, object]], int | None, str]] = [
            ("missing references", [], None, "krr-protected-refs-successor-v1"),
            ("wrong count", self.references, 39, "krr-protected-refs-successor-v1"),
            ("wrong schema", self.references, 40, "krr-protected-refs-other-v1"),
            ("duplicate path and inode", [*self.references[:-1], self.references[0]], 40,
             "krr-protected-refs-successor-v1"),
            ("extra row field", [{**self.references[0], "unexpected": True}, *self.references[1:]], 40,
             "krr-protected-refs-successor-v1"),
            ("replaced inode", [{**self.references[0], "ino": gate._integer(self.references[0]["ino"], "ino") + 1},
                                *self.references[1:]], 40, "krr-protected-refs-successor-v1"),
            ("wrong device", [{**self.references[0], "dev": gate._integer(self.references[0]["dev"], "dev") + 1},
                              *self.references[1:]], 40, "krr-protected-refs-successor-v1"),
            ("wrong mode", [{**self.references[0], "mode": gate._integer(self.references[0]["mode"], "mode") ^ 0o100},
                            *self.references[1:]], 40, "krr-protected-refs-successor-v1"),
            ("noncanonical path", [{**self.references[0], "path": str(self.root) + "/./ref-0"},
                                   *self.references[1:]], 40, "krr-protected-refs-successor-v1"),
        ]
        for label, references, count, schema in cases:
            self.write_registry(references, physical_count=count, schema=schema)
            self.rebind()
            with self.subTest(case=label), self.assertRaises((ValueError, RuntimeError)):
                self.binding()

        symlink = self.root / "ref-symlink"
        symlink.symlink_to(self.root / "ref-0")
        symlink_record = {**self.references[0], "path": str(symlink)}
        self.write_registry([symlink_record, *self.references[1:]])
        self.rebind()
        with self.assertRaises((ValueError, RuntimeError)):
            self.binding()

        hardlink = self.root / "ref-hardlink"
        os.link(self.root / "ref-0", hardlink)
        hardlink_info = hardlink.stat()
        hardlink_record = {**self.references[0], "path": str(hardlink),
                           "dev": hardlink_info.st_dev, "ino": hardlink_info.st_ino,
                           "mode": hardlink_info.st_mode}
        self.write_registry([*self.references[:-1], hardlink_record])
        self.rebind()
        with self.assertRaises((ValueError, RuntimeError)):
            self.binding()

        self.registry.write_bytes(b"{")
        self.rebind()
        with self.assertRaises((ValueError, RuntimeError)):
            self.binding()

        self.write_registry(self.references)
        self.rebind()
        self.assertEqual(len(self.binding().references), len(self.references))

    def test_standalone_metadata_and_source_mutation_reject_before_guard(self) -> None:
        cases: list[tuple[str, object]] = [("target_directory", str(self.root / "other")),
                                         ("workspace_root", str(self.root)), ("packages", []),
                                         ("packages", [{"manifest_path": str(self.root / "Cargo.toml"), "name": "krr-html-performance-harness"}]),
                                         ("build_directory", str(self.root / "other"))]
        original = dict(self.metadata)
        for field, value in cases:
            self.commands.clear()
            self.metadata = {**original, field: value}
            with self.subTest(field=field), self.assertRaises((ValueError, RuntimeError)):
                self.invoke()
            self.assertEqual(len(self.commands), 1)
        self.metadata = original
        manifest = self.harness / "Cargo.toml"
        with self.assertRaisesRegex(ValueError, "source changed during metadata"):
            self.invoke(mutation=lambda: manifest.write_bytes(b"changed source"))
        self.assertEqual(len(self.commands), 2)

    def test_unapproved_historical_source_is_rejected_before_metadata_and_build(self) -> None:
        selected = reference.ActiveReference("selected", "a" * 40, "b" * 64, "c" * 64, {})
        history = self.root / "tmp/reference"
        binding = self.binding()
        def query(root: Path, args: Sequence[str], input_bytes: bytes | None, text: bool) -> str:
            del root, args, input_bytes, text
            return ""
        with patch.dict(os.environ, self.environment, clear=True), \
             patch.object(shutil, "which", return_value=str(self.cargo)), \
             patch.object(source_materialization, "verify_selected_source",
                          side_effect=ValueError("historical selection rejected")), \
             patch.object(typed_producer, "_measurement_command") as command:
            with self.assertRaisesRegex(ValueError, "historical selection rejected"):
                typed_producer.guarded_arm_build(
                    self.root, history / gate.HARNESS_ROOT, "candidate", binding, self.source_records,
                    self.root / "tmp/builds/baseline", historical_source=(history, selected), git_query=query)
        command.assert_not_called()
