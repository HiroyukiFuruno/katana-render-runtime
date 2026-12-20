from __future__ import annotations

from pathlib import Path
from unittest.mock import patch
import macos_binding_check
import macos_rust_manifest
import os
import tempfile
import unittest

from mac_fixture_api import EVIDENCE
from mac_fixture_base import EvidenceCase
from mac_fixture_metadata import (
    BASE,
    HEAD,
    NOW,
    REPOSITORY,
    RUST_COMPONENT_DIGESTS,
    STABLE_RUST,
    fixture_host_tool_proof,
)
from mac_fixture_receipt import snapshots


class RustManifestEvidenceTest(EvidenceCase):
    def test_rust_tools_must_match_official_stable_manifest(self) -> None:
        current = {
            "rustc": f"rustc {STABLE_RUST['rustc']}",
            "cargo": f"cargo {STABLE_RUST['cargo_cli']}",
            "clippy": f"clippy {STABLE_RUST['clippy_cli']}",
            "rustfmt": f"rustfmt {STABLE_RUST['rustfmt_cli']}",
        }
        EVIDENCE.validate_stable_rust_tools(current, STABLE_RUST)
        rejected = (
            {**current, "rustc": "rustc 1.91.0-nightly (nightly-hash 2025-09-14)"},
            {**current, "rustc": "rustc 1.91.0-beta (beta-hash 2025-09-14)"},
            {**current, "rustc": "rustc 1.89.0 (older-stable-hash 2025-08-01)"},
            {**current, "cargo": "cargo 1.98.0 (olderhash1 2026-08-20)"},
            {**current, "cargo": "cargo 0.100.0 (5f94df478 2026-08-27)"},
            {**current, "clippy": "clippy 0.1.98 (olderhash 2026-08-20)"},
            {**current, "rustfmt": "rustfmt 1.9.0-stable (olderhash 2026-08-20)"},
        )
        for tools in rejected:
            with self.subTest(tools=tools):
                with self.assertRaises(EVIDENCE.EvidenceError):
                    EVIDENCE.validate_stable_rust_tools(tools, STABLE_RUST)

    @unittest.skipUnless(os.name == "posix", "Cargo component dispatch fixture requires POSIX executables")
    def test_cargo_dispatch_probes_path_selected_clippy_and_rustfmt(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            bin_dir = Path(directory)
            for executable, output in (
                ("cargo-clippy", "clippy 0.1.98 (stale 2026-08-20)"),
                ("cargo-fmt", "rustfmt 1.9.0-stable (stale 2026-08-20)"),
            ):
                path = bin_dir / executable
                path.write_text(f"#!/bin/sh\nprintf '%s\\n' '{output}'\n", encoding="utf-8")
                path.chmod(0o755)
            environment = {**os.environ, "PATH": f"{directory}{os.pathsep}{os.environ['PATH']}"}
            binding = EVIDENCE.CommandBinding(
                "/bin", {}, {}, RUST_COMPONENT_DIGESTS, fixture_host_tool_proof(),
            )
            just = EVIDENCE.JustBinding(
                Path("/trusted/just"), "just 1.40.0", "1.40.0", "just-1.40.0-aarch64-apple-darwin.tar.gz",
                "https://github.com/casey/just/releases/download/1.40.0/just-1.40.0-aarch64-apple-darwin.tar.gz",
                "a" * 64, "b" * 64,
            )
            with patch.object(macos_binding_check, "assert_command_binding"):
                selected = EVIDENCE.cargo_component_versions(environment, binding, just)
            self.assertEqual(selected["clippy"], "clippy 0.1.98 (stale 2026-08-20)")
            self.assertEqual(selected["rustfmt"], "rustfmt 1.9.0-stable (stale 2026-08-20)")
            with self.assertRaises(EVIDENCE.EvidenceError):
                EVIDENCE.validate_stable_rust_tools({**selected, **{
                    "rustc": f"rustc {STABLE_RUST['rustc']}", "cargo": f"cargo {STABLE_RUST['cargo_cli']}",
                }}, STABLE_RUST)

    def test_parses_rustc_and_cargo_versions_from_official_channel_fixture(self) -> None:
        fixture = '''\
[pkg.rustc]
version = "1.99.0 (b940084d7 2026-09-28)"
git_commit_hash = "b940084d7eb6a299eb4bfeb8e34901bc051e7ac4"

[pkg.rustc.target.aarch64-apple-darwin]
available = true

[pkg.cargo]
version = "0.100.0 (5f94df478 2026-08-27)"

[pkg.clippy-preview]
version = "0.1.99"
git_commit_hash = "b940084d7eb6a299eb4bfeb8e34901bc051e7ac4"

[pkg.rustfmt-preview]
version = "1.10.0"
git_commit_hash = "b940084d7eb6a299eb4bfeb8e34901bc051e7ac4"
'''
        self.assertEqual(EVIDENCE.parse_stable_manifest_versions(fixture), STABLE_RUST)
        fixed = STABLE_RUST["rustc"].replace("1.99.0", EVIDENCE.SUPPORTED_RUST_RELEASE)
        manifest = fixture.replace(STABLE_RUST["rustc"], fixed)
        with patch.object(EVIDENCE.request, "urlopen") as open_manifest:
            response = open_manifest.return_value.__enter__.return_value
            response.geturl.return_value = EVIDENCE.RUST_RELEASE_MANIFEST_URL
            response.read.return_value = manifest.encode()
            self.assertEqual(EVIDENCE.read_release_manifest()[1]["rustc"], fixed)
            self.assertEqual(open_manifest.call_args.args[0].full_url, EVIDENCE.RUST_RELEASE_MANIFEST_URL)

            response.read.return_value = fixture.encode()
            with self.assertRaisesRegex(EVIDENCE.EvidenceError, "does not match the CI toolchain"):
                EVIDENCE.read_release_manifest()

            response.geturl.return_value = "https://static.rust-lang.org/dist/channel-rust-stable.toml"
            with self.assertRaisesRegex(EVIDENCE.EvidenceError, "redirected"):
                EVIDENCE.read_release_manifest()

    def test_missing_proof_skips_official_manifest_network_lookup(self) -> None:
        with patch.object(macos_rust_manifest, "fetch_stable_manifest_versions") as fetch_manifest:
            self.assertFalse(EVIDENCE.verify_from_api(
                REPOSITORY, 7, expected_base=BASE, expected_head=HEAD,
                fetch=snapshots(None), now=NOW, expected_workflow_digest="d" * 64,
            ))
        fetch_manifest.assert_not_called()

    def test_manifest_derives_cli_cargo_version_from_rust_release_not_internal_version(self) -> None:
        fixture = '''\
[pkg.rustc]
version = "1.99.0 (b940084d7 2026-09-28)"
git_commit_hash = "b940084d7eb6a299eb4bfeb8e34901bc051e7ac4"

[pkg.cargo]
version = "0.100.0 (5f94df478 2026-08-27)"

[pkg.clippy-preview]
version = "0.1.99"
git_commit_hash = "b940084d7eb6a299eb4bfeb8e34901bc051e7ac4"

[pkg.rustfmt-preview]
version = "1.10.0"
git_commit_hash = "b940084d7eb6a299eb4bfeb8e34901bc051e7ac4"
'''
        parsed = EVIDENCE.parse_stable_manifest_versions(fixture)
        self.assertEqual(parsed["cargo_cli"], "1.99.0 (5f94df478 2026-08-27)")
        self.assertEqual(parsed["clippy_cli"], STABLE_RUST["clippy_cli"])
        self.assertEqual(parsed["rustfmt_cli"], STABLE_RUST["rustfmt_cli"])
        mismatched_component = fixture.replace(
            'git_commit_hash = "b940084d7eb6a299eb4bfeb8e34901bc051e7ac4"\n\n[pkg.rustfmt-preview]',
            'git_commit_hash = "0000000000000000000000000000000000000000"\n\n[pkg.rustfmt-preview]',
        )
        with self.assertRaises(EVIDENCE.EvidenceError):
            EVIDENCE.parse_stable_manifest_versions(mismatched_component)
        for cargo in (
            "cargo 0.100.0 (5f94df478 2026-08-27)",
            "cargo 1.98.0 (5f94df478 2026-08-27)",
            "cargo 1.99.0-nightly (5f94df478 2026-08-27)",
        ):
            with self.subTest(cargo=cargo), self.assertRaises(EVIDENCE.EvidenceError):
                EVIDENCE.validate_stable_rust_tools(
                    {"rustc": "rustc 1.99.0 (b940084d7 2026-09-28)", "cargo": cargo,
                     "clippy": f"clippy {STABLE_RUST['clippy_cli']}",
                     "rustfmt": f"rustfmt {STABLE_RUST['rustfmt_cli']}"}, parsed
                )
