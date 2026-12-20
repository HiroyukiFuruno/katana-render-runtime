from __future__ import annotations

from dataclasses import replace
import json
import os
from unittest.mock import patch

from cargo_capacity_guard_different_flags_ownership import DifferentFlagsAnchor, DifferentFlagsOwnership
from cargo_capacity_guard_library_alias_ownership import (
    _combined_verification, classifier_paths, create_library_alias_ownership,
    library_alias_groups,
)
from cargo_capacity_guard_selected_cache_ownership import SelectedCacheOwnership
from cargo_capacity_guard_library_alias_ownership_test_archive_fixtures import ArchiveBase


class LibraryAliasTests(ArchiveBase):
    def test_factory_enables_standard_metadata_only_for_metadata_mode(self) -> None:
        modes = ((False, False, False), (False, True, False), (True, False, True))
        for metadata_only, archives_only, expected in modes:
            with self.subTest(metadata_only=metadata_only, archives_only=archives_only):
                self.assertEqual(
                    self.factory_metadata_opt_in(metadata_only=metadata_only, archives_only=archives_only),
                    expected,
                )

    def test_positive_metadata_alias_has_no_fingerprint_requirement(self) -> None:
        self.assertFalse(self.proof.archives_only)
        self.assertEqual(self.groups(), 1)

    def test_combined_recheck_keeps_the_original_owner_and_propagates_failure(self) -> None:
        calls: list[str] = []
        cache = SelectedCacheOwnership(self.root, self.target, self.profile, (), lambda: calls.append("cache"))
        combined = _combined_verification(cache, lambda: calls.append("alias"))
        combined()
        self.assertEqual(calls, ["cache", "alias"])
        def fail() -> None:
            raise RuntimeError("original cache rejected")
        with self.assertRaisesRegex(RuntimeError, "original cache rejected"):
            _combined_verification(replace(cache, verify=fail), lambda: self.fail("alias must not hide rejection"))()
        with self.assertRaisesRegex(RuntimeError, "original cache rejected"):
            _combined_verification(cache, fail)()

    def test_compiler_configuration_rejects_before_classifier_queries(self) -> None:
        from cargo_capacity_guard import selected_namespace_supported

        directory = self.root / ".cargo"
        directory.mkdir()
        config = directory / "config.toml"
        variants = [f'[build]\n{key} = "unsupported"\n' for key in (
            "rustc", "rustc-wrapper", "rustc-workspace-wrapper", "rustflags")]
        variants.append('[target.host]\nrustflags = []\n')
        with patch.dict(os.environ, {"CARGO_HOME": str(self.root / "cargo-home")}, clear=True):
            for content in variants:
                with self.subTest(content=content):
                    config.write_text(content)
                    self.assertFalse(selected_namespace_supported(self.root))
                    with patch("cargo_capacity_guard._selected_input_check") as check:
                        with self.assertRaisesRegex(RuntimeError, "compiler overrides"):
                            create_library_alias_ownership(self.root, self.target,
                                {"target_directory": str(self.target)}, "unused", self.root / "logs")
                        check.assert_not_called()
            config.write_text('[build]\njobs = 1\n')
            self.assertTrue(selected_namespace_supported(self.root))

    def test_classifier_requires_canonical_existing_target_paths(self) -> None:
        self.assertEqual(classifier_paths(str(self.metadata), self.target, sweep=False),
                         frozenset({self.metadata}))
        for value in (str(self.root), "relative", str(self.target / "absent")):
            with self.subTest(value=value), self.assertRaises((RuntimeError, FileNotFoundError)):
                classifier_paths(value, self.target, sweep=False)

    def test_sweep_debug_json_paths_are_decoded_without_evaluation(self) -> None:
        raw = "[TRACE] other\n[DEBUG] Would remove: " + json.dumps(str(self.alias))
        self.assertEqual(classifier_paths(raw, self.target, sweep=True), frozenset({self.alias}))
        for raw in ('[INFO] Would remove: "unknown"', '[DEBUG] Would remove: 0'):
            with self.subTest(raw=raw), self.assertRaises(RuntimeError):
                classifier_paths(raw, self.target, sweep=True)

    def test_duplicate_and_symlink_classifier_paths_reject(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "repeats"):
            classifier_paths(str(self.metadata) + "\n" + str(self.metadata), self.target, sweep=False)
        link = self.deps / "link"
        link.symlink_to(self.metadata)
        with self.assertRaises(RuntimeError):
            classifier_paths(str(link), self.target, sweep=False)

    def test_either_classifier_missing_keeps_unknown_owner(self) -> None:
        for proof in (replace(self.proof, cargo_selected=frozenset()),
                      replace(self.proof, sweep_selected=frozenset())):
            with self.subTest(proof=proof):
                self.assertEqual(self.groups(proof), 0)

    def test_external_hardlink_prevents_alias_closure(self) -> None:
        os.link(self.metadata, self.root / "outside-target")
        self.assertEqual(self.groups(), 0)

    def test_unknown_alias_role_is_retained(self) -> None:
        os.link(self.metadata, self.profile / "unknown")
        self.assertEqual(self.groups(), 0)

    def test_incremental_only_inode_is_not_the_admitted_two_role_contract(self) -> None:
        self.alias.unlink()
        self.assertEqual(self.groups(), 0)

    def test_working_session_is_not_admitted_even_with_finalized_payload(self) -> None:
        working = self.session.with_name("s-0000000001-0000001-working")
        self.session.rename(working)
        proof = replace(self.proof, cargo_selected=frozenset({working / "metadata.rmeta"}))
        self.assertEqual(self.groups(proof), 0)

    def test_unselected_incremental_alias_is_not_inferred_from_prefix(self) -> None:
        extra = self.session / "alias.o"
        os.link(self.metadata, extra)
        self.assertEqual(self.groups(), 0)

    def test_protected_inode_and_directory_descendants_are_retained(self) -> None:
        files = self.census()
        value = self.metadata.stat()
        self.assertFalse(library_alias_groups(self.proof, files, {(value.st_dev, value.st_ino)}, []))
        self.assertFalse(library_alias_groups(self.proof, files, set(), [self.deps]))

    def test_unavailable_debug_capture_preserves_metadata_and_omits_base_objects(self) -> None:
        proof, _objects = self.base_object_group()
        groups = library_alias_groups(proof, self.census(), set(), [])
        self.assertTrue(self.metadata_groups(groups))
        self.assertFalse(self.selected_object_paths(groups))

    def test_unclassified_archive_alias_is_not_admitted_in_metadata_only_fallback(self) -> None:
        archive = self.session / "output.rlib"
        os.link(self.metadata, archive)
        proof = replace(self.proof, cargo_selected=self.proof.cargo_selected | {archive})
        self.assertFalse(library_alias_groups(proof, self.census(), set(), []))

    def test_metadata_only_excludes_different_flags_archives_and_dylibs_but_default_keeps_them(self) -> None:
        for role in ("rlib", "dylib"):
            with self.subTest(role=role):
                proof, anchor = self.different_flags_library_group(role)
                files = self.census()
                default_groups = library_alias_groups(proof, files, set(), [])
                self.assertTrue(any(anchor in {path for path, _ in group.files} for group in default_groups))
                metadata_groups = library_alias_groups(replace(proof, metadata_only=True), files, set(), [])
                self.assertTrue(self.metadata_groups(metadata_groups))
                self.assertFalse(any(anchor in {path for path, _ in group.files} for group in metadata_groups))

    def test_metadata_only_excludes_mixed_object_aliases(self) -> None:
        crate = "oldflagsobject"
        digest = "3" * 16
        anchor = self.deps / f"{crate}-{digest}.0.rcgu.o"
        anchor.write_bytes(b"object output")
        session_owner = self.profile / "incremental" / f"{crate}-{'c' * 13}"
        session = session_owner / ("s-0000000003-0000003-" + "d" * 25)
        session.mkdir(parents=True)
        output = session / "output.o"
        os.link(anchor, output)
        fingerprint = session_owner / f"lib-{crate}.json"
        flags = DifferentFlagsOwnership(
            self.target, {anchor: DifferentFlagsAnchor(fingerprint, crate, "object")},
            frozenset({output}), lambda: None,
        )
        proof = replace(
            self.proof, cargo_selected=self.proof.cargo_selected | {output},
            sweep_selected=self.proof.sweep_selected | {anchor}, different_flags=flags, metadata_only=True,
        )
        groups = library_alias_groups(proof, self.census(), set(), [])
        self.assertTrue(self.metadata_groups(groups))
        self.assertFalse(any({anchor, output} & {path for path, _ in group.files} for group in groups))
