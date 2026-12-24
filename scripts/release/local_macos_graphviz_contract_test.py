from __future__ import annotations

import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch

import local_macos_tool_provenance as provenance
import macos_host
from mac_fixture_api import EVIDENCE, comment_body
from mac_fixture_base import EvidenceCase
from mac_fixture_metadata import BASE, HEAD, NOW, REPOSITORY, fixture_host_tool_proof
from mac_fixture_receipt import snapshots, valid_comment
from mac_tool_fixture import OfficialFixture
from macos_graphviz_launcher import expected_command
from macos_temurin import JAVA_RELEASE_API
from macos_tool_model import HostToolProof, InventoryEntry, ProvenanceError


class OfficialMetadataTest(TestCase):
    def test_authenticated_get_is_exclusive_to_temurin_metadata(self) -> None:
        fixture = OfficialFixture()
        github = Mock(return_value=fixture.json(JAVA_RELEASE_API))
        with patch.object(macos_host, "fetch_official_json", side_effect=fixture.json) as public, \
                patch.object(provenance, "fetch_official_archive", side_effect=fixture.download):
            proof = macos_host.fetch_official_host_tool_proof("27.2.1", github_get=github)
        github.assert_called_once_with(JAVA_RELEASE_API.removeprefix("https://api.github.com/"))
        self.assertEqual(len(public.call_args_list), 2)
        for call in public.call_args_list:
            self.assertTrue(call.args[0].startswith("https://formulae.brew.sh/api/formula/"))
        self.assertIn("/bin/dot", proof.dot_path)

    def test_private_bottle_cannot_silently_use_host_homebrew(self) -> None:
        fixture = OfficialFixture(external_dependency="@@HOMEBREW_PREFIX@@/opt/cairo/lib/libcairo.2.dylib")
        proof = fixture.proof()
        self.assertTrue(proof.relocatable)
        with self.assertRaises(ProvenanceError):
            provenance.verify_installed_host_tools(proof, Path.cwd())


class GraphvizReceiptTest(EvidenceCase):
    proof: HostToolProof

    def setUp(self) -> None:
        super().setUp()
        original: object = fixture_host_tool_proof()
        if not isinstance(original, HostToolProof):
            raise AssertionError("expected concrete tool proof")
        self.proof = original._replace(relocatable=True)

    def accepted(self, path: str, digest: str) -> bool:
        comment = valid_comment()
        payload = json.loads(comment_body(comment).split("\n", 1)[1])
        tools = payload["tools"]
        command = json.loads(tools["command_binding"])
        command["executables"]["dot"] = [path, digest]
        tools["command_binding"] = json.dumps(command)
        comment["body"] = EVIDENCE.MARKER + "\n" + json.dumps(payload)
        with patch.object(macos_host, "fetch_official_host_tool_proof", return_value=self.proof):
            return bool(EVIDENCE.verify_from_api(
                REPOSITORY, 7, expected_base=BASE, expected_head=HEAD,
                fetch=snapshots(comment), now=NOW, expected_workflow_digest="d" * 64,
            ))

    def test_verified_launcher_must_match_official_inputs_and_private_location(self) -> None:
        just = Path("/tmp/krr-local-macos-inputs-fixture/trusted-just/just")
        path, digest = expected_command(self.proof, just)
        self.assertTrue(self.accepted(path, digest))
        self.assertFalse(self.accepted(path, "0" * 64))
        self.assertFalse(self.accepted("/tmp/dot", digest))
        self.assertFalse(self.accepted(self.proof.dot_path, self.proof.graphviz_files[self.proof.dot_path].value))
        other = self.proof._replace(graphviz_files={self.proof.dot_path: InventoryEntry("file", 0o111, "e" * 64)})
        self.assertFalse(self.accepted(*expected_command(other, just)))
