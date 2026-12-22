from __future__ import annotations

from collections.abc import Callable
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import local_macos_tool_provenance as PROVENANCE
from macos_formula import _formula
from macos_official_sources import _unique_object
from mac_tool_fixture import OfficialFixture, bottle_files, fixture_array, fixture_object, formula


class OfficialDerivationTest(unittest.TestCase):
    def test_pure_official_derivation_authenticates_native_dependency_and_jvm_tree(self) -> None:
        fixture = OfficialFixture()
        with patch.object(Path, "read_bytes", side_effect=AssertionError("remote derivation must not read local installations")), patch.object(
            Path, "lstat", side_effect=AssertionError("remote derivation must not inspect local installations")
        ):
            proof = fixture.proof()
        self.assertIn("/opt/homebrew/Cellar/cairo/1.0/lib/libcairo.2.dylib", proof.graphviz_files)
        self.assertIn("lib/server/libjvm.dylib", proof.java_files)
        self.assertIn("lib/modules", proof.java_files)
        self.assertEqual(PROVENANCE.resolve_inventory_path(proof.graphviz_files, "/opt/homebrew/bin/dot"), proof.dot_path)
        self.assertEqual(len(fixture.requests), 3)
        self.assertFalse(any("compiler-only" in value for value in fixture.requests))
        self.assertEqual(json.loads(json.dumps(PROVENANCE.serialized_host_tool_proof(proof)))["policy"], PROVENANCE.TOOL_PROVENANCE_POLICY)

    def test_current_official_formula_revision_and_versioned_namespace_are_supported(self) -> None:
        value = formula("openssl@3", b"fixture", [])
        value["revision"] = 2
        identity, _ = _formula(value, "openssl@3", "arm64_golden_gate")
        self.assertEqual(identity["version"], "1.0_2")
        self.assertIn("/openssl/3/", identity["url"])

    def test_supported_os_selects_native_bottle_and_unknown_os_declines(self) -> None:
        for version, tag in (("26.0", "arm64_tahoe"), ("27.2.1", "arm64_golden_gate")):
            proof = OfficialFixture().proof(version)
            self.assertTrue(all(value["bottle_tag"] == tag for value in proof.identities["graphviz"]))
        for unsupported in ("14.7", "27", "15;evil", "", None):
            with self.subTest(version=unsupported), self.assertRaises(PROVENANCE.ProvenanceError):
                OfficialFixture().proof(unsupported)

    def test_official_all_bottle_is_supported_but_linux_only_is_not(self) -> None:
        value = formula("certificates", b"official certificates", [])
        files = bottle_files(value)
        files["all"] = files.pop("arm64_golden_gate")
        files.pop("arm64_tahoe")
        identity, _ = _formula(value, "certificates", "arm64_golden_gate")
        self.assertEqual(identity["bottle_tag"], "all")
        files["arm64_linux"] = files.pop("all")
        with self.assertRaises(PROVENANCE.ProvenanceError):
            _formula(value, "certificates", "arm64_golden_gate")

    def test_metadata_url_digest_name_and_runtime_classes_fail_closed(self) -> None:
        for field, replacement in (("full_name", "foreign/graphviz"), ("dependencies", ["../../foreign"]),
                                   ("recommended_dependencies", ["cairo"]), ("runtime_dependencies", "unknown")):
            fixture = OfficialFixture()
            fixture.formulas["graphviz"][field] = replacement
            with self.subTest(field=field), self.assertRaises(PROVENANCE.ProvenanceError):
                fixture.proof()

    def test_explicit_runtime_metadata_must_match_recursive_selected_versions(self) -> None:
        fixture = OfficialFixture()
        fixture.formulas["graphviz"]["runtime_dependencies"] = [
            {"full_name": "cairo", "version": "1.0", "revision": 0, "declared_directly": True},
        ]
        fixture.proof()
        fixture_object(fixture_array(fixture.formulas["graphviz"]["runtime_dependencies"])[0])["version"] = "0.9"
        with self.assertRaises(PROVENANCE.ProvenanceError):
            fixture.proof()
        for field, replacement in (("url", "https://evil.example/archive"), ("sha256", "f" * 63), ("cellar", "/untrusted/Cellar")):
            fixture = OfficialFixture()
            fixture_object(bottle_files(fixture.formulas["graphviz"])["arm64_golden_gate"])[field] = replacement
            with self.subTest(field=field), self.assertRaises(PROVENANCE.ProvenanceError):
                fixture.proof()

    def test_java_release_identity_and_asset_ambiguity_fail_closed(self) -> None:
        variants: list[Callable[[dict[str, object]], None]] = [lambda value: value.update(draft=True), lambda value: value.update(prerelease=True),
                    lambda value: value.update(tag_name="jdk-17.0.1+1"),
                    lambda value: value.update(tag_name="jdk-21.0.12+1"),
                    lambda value: fixture_array(value["assets"]).append(copy.deepcopy(fixture_array(value["assets"])[0])),
                    lambda value: fixture_object(fixture_array(value["assets"])[0]).update(digest="sha256:" + "0" * 64),
                    lambda value: fixture_object(fixture_array(value["assets"])[0]).update(browser_download_url="https://github.com/foreign/runtime/archive.tar.gz")]
        for change in variants:
            fixture = OfficialFixture()
            change(fixture.release)
            with self.assertRaises(PROVENANCE.ProvenanceError):
                fixture.proof()

    def test_missing_official_artifact_or_metadata_declines_without_executing_installer(self) -> None:
        fixture = OfficialFixture()
        bottle_files(fixture.formulas["graphviz"]).pop("arm64_golden_gate")
        with self.assertRaises(PROVENANCE.ProvenanceError):
            fixture.proof()
        with self.assertRaises(PROVENANCE.ProvenanceError):
            PROVENANCE.fetch_official_host_tool_proof("27.2.1", fetch_json=lambda _url: None,
                                                     fetch_archive=lambda _url: self.fail("must not download"))

    def test_duplicate_json_keys_are_rejected(self) -> None:
        with self.assertRaises(PROVENANCE.ProvenanceError):
            json.loads('{"digest":"good","digest":"bad"}', object_pairs_hook=_unique_object)
