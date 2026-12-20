from __future__ import annotations

from unittest.mock import patch
import macos_host
import macos_rust_manifest
import macos_rust_proof
import unittest

from mac_fixture_api import EVIDENCE
from mac_fixture_bun import FixtureDownloadResponse
from mac_fixture_metadata import STABLE_RUST, fixture_host_tool_proof
from mac_fixture_rust import fixture_rust_proof


class EvidenceCase(unittest.TestCase):
    def setUp(self) -> None:
        patcher = patch.object(macos_rust_manifest, "fetch_stable_manifest_versions", return_value=STABLE_RUST)
        patcher.start()
        self.addCleanup(patcher.stop)
        bun_asset_patcher = patch.object(
            EVIDENCE.request, "urlopen", return_value=FixtureDownloadResponse(),
        )
        bun_asset_patcher.start()
        self.addCleanup(bun_asset_patcher.stop)
        rust_proof_patcher = patch.object(
            macos_rust_proof, "fetch_official_rust_component_proof", return_value=fixture_rust_proof(),
        )
        rust_proof_patcher.start()
        self.addCleanup(rust_proof_patcher.stop)
        host_tool_patcher = patch.object(
            macos_host, "fetch_official_host_tool_proof", return_value=fixture_host_tool_proof(),
        )
        host_tool_patcher.start()
        self.addCleanup(host_tool_patcher.stop)
        verify_host_tools_patcher = patch.object(macos_host, "verify_installed_host_tools")
        verify_host_tools_patcher.start()
        self.addCleanup(verify_host_tools_patcher.stop)
