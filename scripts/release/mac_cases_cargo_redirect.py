from __future__ import annotations

from pathlib import Path
from unittest.mock import patch
import macos_policy
import subprocess
import tempfile

from mac_fixture_api import EVIDENCE
from mac_fixture_base import EvidenceCase
from mac_fixture_collector import collector_environment


class CargoRedirectEvidenceTest(EvidenceCase):
    def test_real_cargo_alias_redirect_is_rejected_before_evidence_collection(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            root = base / "repository"
            cargo_home = base / "cargo-home"
            root.mkdir()
            cargo_home.mkdir()
            (cargo_home / "config.toml").write_text(
                '[alias]\nclippy = "--help"\nfmt = "--help"\n', encoding="utf-8",
            )
            environment = {
                "HOME": str(base), "CARGO_HOME": str(cargo_home),
                "RUSTUP_HOME": EVIDENCE.os.environ.get("RUSTUP_HOME", str(Path(EVIDENCE.os.environ["HOME"]) / ".rustup")),
                "PATH": EVIDENCE.os.environ["PATH"],
            }
            redirected_commands = (
                (("clippy", "--version"), "clippy "),
                (("fmt", "--version"), "rustfmt "),
                (("clippy", "--", "-D", "warnings"), "clippy "),
                (("fmt", "--all", "--", "--check"), "rustfmt "),
            )
            for arguments, expected_prefix in redirected_commands:
                dispatched = subprocess.run(
                    ("cargo", *arguments), cwd=root, env=environment,
                    text=True, capture_output=True,
                )
                if dispatched.returncode == 0:
                    self.assertTrue(dispatched.stdout.startswith("Rust's package manager"))
                    self.assertFalse(dispatched.stdout.startswith(expected_prefix))
                else:
                    self.assertIn("alias", dispatched.stderr.lower())
            with patch.object(macos_policy, "ROOT", root), patch.dict(EVIDENCE.os.environ, environment, clear=True):
                with self.assertRaisesRegex(EVIDENCE.EvidenceError, r"Cargo config aliases for clippy/fmt"):
                    collector_environment(Path(directory) / "isolated-cargo-target")


    def test_cargo_source_replacement_rejects_local_and_alternate_registries(self) -> None:
        local_source = (
            '[source.crates-io]\nreplace-with = "proof-vendor"\n'
            '[source.proof-vendor]\ndirectory = "vendor"\n'
        )
        alternate_registry = (
            '[source.crates-io]\nreplace-with = "proof-mirror"\n'
            '[source.proof-mirror]\nregistry = "sparse+https://example.invalid/index/"\n'
        )
        cases = (
            ("repo", "config.toml", local_source),
            ("ancestor", "config", alternate_registry),
            ("cargo_home", "config.toml", local_source),
            ("relative_cargo_home", "config", alternate_registry),
        )
        for location, filename, content in cases:
            with self.subTest(location=location), tempfile.TemporaryDirectory() as directory:
                base = Path(directory)
                root = base / "repository"
                config_parent = {
                    "repo": root / ".cargo",
                    "ancestor": base / ".cargo",
                    "cargo_home": root / "absolute-cargo-home",
                    "relative_cargo_home": root / "relative-cargo-home",
                }[location]
                config_parent.mkdir(parents=True)
                (config_parent / filename).write_text(content, encoding="utf-8")
                cargo_home = {
                    "repo": str(base / "unused-cargo-home"),
                    "ancestor": str(base / "unused-cargo-home"),
                    "cargo_home": str(root / "absolute-cargo-home"),
                    "relative_cargo_home": "relative-cargo-home",
                }[location]
                with patch.object(macos_policy, "ROOT", root), patch.dict(EVIDENCE.os.environ, {
                    "HOME": str(base), "CARGO_HOME": cargo_home, "PATH": "/usr/bin",
                }, clear=True):
                    with self.assertRaisesRegex(EVIDENCE.EvidenceError, r"Cargo config source replacement"):
                        collector_environment(Path(directory) / "isolated-cargo-target")
