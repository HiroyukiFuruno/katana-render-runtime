from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import local_macos_tool_provenance as PROVENANCE
import macos_installed_tools
from macos_native_libraries import _native_dependencies
from mac_tool_fixture import OfficialFixture, archive, formula, macho


class InstallationTest(unittest.TestCase):
    def test_external_native_library_and_official_wrapper_are_rejected(self) -> None:
        for fixture in (OfficialFixture(external_dependency="/tmp/libfake.dylib"), OfficialFixture(graphviz_wrapper=True),
                        OfficialFixture(external_dependency="/usr/lib/../../tmp/libfake.dylib")):
            with self.assertRaises(PROVENANCE.ProvenanceError):
                fixture.proof()

    def test_earlier_unclassified_rpath_cannot_be_hidden_by_later_authentic_match(self) -> None:
        fixture = OfficialFixture()
        fixture.graphviz_contents["graphviz/1.0/bin/dot"] = macho(("@rpath/libcairo.2.dylib",),
            ("/tmp/hostile", "/opt/homebrew/opt/cairo/lib"))
        fixture.bottles["graphviz"] = archive(fixture.graphviz_contents)
        fixture.formulas["graphviz"] = formula("graphviz", fixture.bottles["graphviz"], ["cairo"])
        with self.assertRaises(PROVENANCE.ProvenanceError):
            fixture.proof()

    def test_known_absent_in_tree_rpath_then_authentic_match_is_supported(self) -> None:
        fixture = OfficialFixture()
        fixture.graphviz_contents["graphviz/1.0/bin/dot"] = macho(("@rpath/libcairo.2.dylib",),
            ("@executable_path/../lib", "/opt/homebrew/opt/cairo/lib"))
        fixture.bottles["graphviz"] = archive(fixture.graphviz_contents)
        fixture.formulas["graphviz"] = formula("graphviz", fixture.bottles["graphviz"], ["cairo"])
        self.assertIn("graphviz", [value["name"] for value in fixture.proof().identities["graphviz"]])

    def test_java_class_magic_is_not_treated_as_universal_native_code(self) -> None:
        self.assertIsNone(_native_dependencies(bytes.fromhex("cafebabe000000410001")))
        with self.assertRaises(PROVENANCE.ProvenanceError):
            _native_dependencies(bytes.fromhex("cafebabe0000000200000000"))

    def test_installer_receipt_can_change_but_remains_nonexecuting_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            proof, java_home, cellar = OfficialFixture().install(Path(temporary))
            receipt = cellar / "graphviz/1.0/INSTALL_RECEIPT.json"
            receipt.write_text('{"poured_from_bottle":false,"time":999}', encoding="utf-8")
            with patch.object(macos_installed_tools, "CELLAR", str(cellar)):
                PROVENANCE.verify_installed_host_tools(proof, java_home)
                receipt.chmod(0o755)
                with self.assertRaises(PROVENANCE.ProvenanceError):
                    PROVENANCE.verify_installed_host_tools(proof, java_home)

    def test_valid_installed_inventory_and_symlinks_pass_then_tampering_fails(self) -> None:
        mutations = ("dot", "dependency", "plugin", "config", "jvm", "modules", "extra", "missing", "opt-alias", "mode")
        for mutation in mutations:
            with self.subTest(mutation=mutation), tempfile.TemporaryDirectory() as temporary:
                proof, java_home, cellar = OfficialFixture().install(Path(temporary))
                with patch.object(macos_installed_tools, "CELLAR", str(cellar)):
                    PROVENANCE.verify_installed_host_tools(proof, java_home)
                    targets = {"dot": Path(proof.dot_path), "dependency": cellar / "cairo/1.0/lib/libcairo.2.dylib",
                               "plugin": cellar / "graphviz/1.0/lib/graphviz/libgvplugin_core.6.dylib",
                               "config": cellar / "graphviz/1.0/lib/graphviz/config6a",
                               "jvm": java_home / "lib/server/libjvm.dylib", "modules": java_home / "lib/modules"}
                    if mutation in targets:
                        targets[mutation].write_bytes(b"#!/bin/sh\nexit 0\n")
                    elif mutation == "extra":
                        (java_home / "lib/hostile.dylib").write_bytes(macho())
                    elif mutation == "missing":
                        (java_home / "lib/modules").unlink()
                    elif mutation == "opt-alias":
                        alias = cellar.parent / "opt/cairo"
                        alias.unlink()
                        alias.symlink_to(cellar / "graphviz/1.0")
                    else:
                        Path(proof.dot_path).chmod(0o644)
                    with self.assertRaises(PROVENANCE.ProvenanceError):
                        PROVENANCE.verify_installed_host_tools(proof, java_home)
