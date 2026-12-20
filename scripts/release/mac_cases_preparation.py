from __future__ import annotations

from pathlib import Path
from unittest.mock import patch
import json
import macos_bun
import macos_environment
import macos_host
import macos_just
import macos_nextest
import macos_tool_binding
import subprocess
import tempfile

from mac_fixture_api import EVIDENCE, comment_body, require_object_dict, require_string_dict
from mac_fixture_base import EvidenceCase
from mac_fixture_bun import BUN_BINARY_SHA256, fixture_bun_binding
from mac_fixture_collector import collector_validation_patches
from mac_fixture_metadata import REPOSITORY, RUST_COMPONENT_DIGESTS, STABLE_RUST, fixture_host_tool_proof
from mac_fixture_receipt import valid_comment
from mac_fixture_rust import fixture_rust_proof


class PreparationEvidenceTest(EvidenceCase):
    def test_prepare_binds_homebrew_bun_to_official_binary_sha(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            isolated = Path(temporary) / "krr-local-macos-inputs-fixture"
            isolated.mkdir()
            cargo_home = isolated / "cargo-home"
            cargo_home.mkdir()
            cargo_target = isolated / "cargo-target"
            cargo_target.mkdir()
            bun_cache = isolated / "bun-cache"
            bun_cache.mkdir()
            just = EVIDENCE.JustBinding(
                Path("/trusted-just/just"), "just 1.40.0", "1.40.0",
                "just-1.40.0-aarch64-apple-darwin.tar.gz",
                "https://github.com/casey/just/releases/download/1.40.0/just-1.40.0-aarch64-apple-darwin.tar.gz",
                "a" * 64, "b" * 64,
            )
            command_binding = EVIDENCE.CommandBinding(
                "/bin", {}, {}, RUST_COMPONENT_DIGESTS, fixture_host_tool_proof(),
            )
            with (
                patch.object(
                    macos_environment, "command_environment",
                    side_effect=[{"PATH": "/bin"}, {"PATH": "/bin"}],
                ),
                patch.object(macos_just, "download_trusted_just", return_value=just),
                patch.object(macos_nextest, "download_trusted_nextest", return_value=Path("/fixture/cargo-nextest")),
                patch.object(
                    macos_bun, "download_trusted_bun", return_value=fixture_bun_binding(),
                ),
                patch.object(
                    macos_tool_binding, "command_binding", return_value=command_binding,
                ) as command_binding_mock,
                patch.object(
                    macos_host, "macos_product_version", return_value="27.2.1",
                ) as macos_version_mock,
                patch.object(
                    EVIDENCE.subprocess, "run",
                    side_effect=AssertionError("preparation must not invoke host subprocesses"),
                ) as subprocess_run_mock,
            ):
                prepared = EVIDENCE.prepare_command_environment(
                    "token", isolated, cargo_target, cargo_home, bun_cache,
                )

            macos_version_mock.assert_called_once_with()
            subprocess_run_mock.assert_not_called()
            self.assertEqual(prepared, (
                {"PATH": "/bin"}, just, fixture_bun_binding(), command_binding, {"PATH": "/bin"},
            ))
            command_binding_mock.assert_called_once_with(
                {"PATH": "/bin"}, just, BUN_BINARY_SHA256, fixture_rust_proof(),
                fixture_host_tool_proof(), Path("/fixture/cargo-nextest"),
            )


    def test_collector_rejects_non_macos_15_before_preparation(self) -> None:
        with (
            patch.object(EVIDENCE.platform, "system", return_value="Darwin"),
            patch.object(EVIDENCE.platform, "machine", return_value="arm64"),
            patch.object(macos_host, "macos_product_version", return_value="14.7.8"),
            patch.object(EVIDENCE.subprocess, "run") as run,
        ):
            with self.assertRaisesRegex(EVIDENCE.EvidenceError, "requires macOS 26 or 27"):
                EVIDENCE.collect(REPOSITORY, 7, publish=False)
        run.assert_not_called()

    def test_local_proof_version_can_be_same_or_one_major_newer_than_runner(self) -> None:
        self.assertTrue(EVIDENCE.macos_proof_matches_host("26.6.1", "26.5.0"))
        self.assertTrue(EVIDENCE.macos_proof_matches_host("27.2.1", "26.6.1"))
        self.assertFalse(EVIDENCE.macos_proof_matches_host("28.0.0", "26.6.1"))
        self.assertFalse(EVIDENCE.macos_proof_matches_host("25.0.0", "26.6.1"))


    def test_collector_stops_at_first_failed_command_without_publishing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with collector_validation_patches(
                Path(directory),
                {"macos": "15", "architecture": "arm64"},
                subprocess.CompletedProcess([], 9, "", "failed"),
            ):
                with self.assertRaisesRegex(EVIDENCE.EvidenceError, "local command failed"):
                    EVIDENCE.collect(REPOSITORY, 7, publish=True)

    def test_collector_rejects_wrong_java_before_quality_commands(self) -> None:
        valid_tools = require_string_dict(
            require_object_dict(json.loads(comment_body(valid_comment()).split("\n", 1)[1]))["tools"],
        )
        versions = {**valid_tools,
            "macos": "27.2.1", "architecture": "arm64", "rustc": "rustc stable",
            "cargo": "cargo stable", "java": 'openjdk version "17.0.13"',
            "java_home": "/Library/Java/JavaVirtualMachines/temurin-17.jdk/Contents/Home",
            "java_vendor": "Eclipse Adoptium",
            "bun": "1.4.5", "just": "just 1.40.0", "graphviz": "dot - graphviz version 12.0.0",
        }
        with tempfile.TemporaryDirectory() as directory:
            with collector_validation_patches(
                Path(directory), versions, subprocess.CompletedProcess([], 0, "", ""),
            ) as run:
                with self.assertRaisesRegex(EVIDENCE.EvidenceError, "Java 21"):
                    EVIDENCE.collect(REPOSITORY, 7, publish=True)
                self.assertEqual(run.call_count, len(EVIDENCE.PREPARATION_COMMANDS) - 1)

    def test_collector_rejects_nonstable_rust_before_quality_commands(self) -> None:
        valid_tools = require_string_dict(
            require_object_dict(json.loads(comment_body(valid_comment()).split("\n", 1)[1]))["tools"],
        )
        versions = {**valid_tools,
            "macos": "27.2.1", "architecture": "arm64",
            "rustc": "rustc 1.91.0-nightly (nightly-hash 2025-09-14)",
            "cargo": f"cargo {STABLE_RUST['cargo_cli']}", "java": 'openjdk version "21.0.12"',
            "java_home": "/Library/Java/JavaVirtualMachines/temurin-21.jdk/Contents/Home",
            "java_vendor": "Eclipse Adoptium",
            "bun": "1.4.5", "just": "just 1.40.0", "graphviz": "dot - graphviz version 12.0.0",
        }
        with tempfile.TemporaryDirectory() as directory:
            with collector_validation_patches(
                Path(directory), versions, subprocess.CompletedProcess([], 0, "", ""),
            ) as run:
                with self.assertRaisesRegex(EVIDENCE.EvidenceError, "current official stable channel"):
                    EVIDENCE.collect(REPOSITORY, 7, publish=True)
                self.assertEqual(run.call_count, len(EVIDENCE.PREPARATION_COMMANDS) - 1)
