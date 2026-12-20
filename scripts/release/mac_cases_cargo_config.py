from __future__ import annotations

from pathlib import Path
from unittest.mock import patch
import macos_policy
import tempfile

from mac_fixture_api import EVIDENCE
from mac_fixture_base import EvidenceCase
from mac_fixture_collector import collector_environment


class CargoConfigEvidenceTest(EvidenceCase):
    def test_cargo_env_config_injection_rejects_local_proof(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config_dir = root / ".cargo"
            config_dir.mkdir()
            (config_dir / "config.toml").write_text(
                '[env]\nJAVA_HOME = { value = "/wrong/jdk", force = true }\n'
                'KRR_PLANTUML_JVM = { value = "/wrong/java", force = true }\n',
                encoding="utf-8",
            )
            with patch.object(macos_policy, "ROOT", root), patch.dict(EVIDENCE.os.environ, {
                "HOME": directory, "CARGO_HOME": str(root / "cargo-home"), "PATH": "/usr/bin",
            }, clear=True):
                with self.assertRaisesRegex(EVIDENCE.EvidenceError, r"Cargo config \[env\]"):
                    collector_environment(Path(directory) / "isolated-cargo-target")

    def test_relative_cargo_home_config_is_resolved_from_repository_root(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "repository"
            cargo_home = root / "relative-cargo-home"
            cargo_home.mkdir(parents=True)
            (cargo_home / "config.toml").write_text(
                '[env]\nJAVA_HOME = { value = "/wrong/jdk", force = true }\n',
                encoding="utf-8",
            )
            with patch.object(macos_policy, "ROOT", root), patch.dict(EVIDENCE.os.environ, {
                "HOME": directory, "CARGO_HOME": "relative-cargo-home", "PATH": "/usr/bin",
            }, clear=True):
                with self.assertRaisesRegex(EVIDENCE.EvidenceError, r"Cargo config \[env\]"):
                    collector_environment(Path(directory) / "isolated-cargo-target")

    def test_cargo_target_linker_config_rejects_triple_cfg_ancestor_and_cargo_home(self) -> None:
        cases = (
            ("repo", ".cargo/config.toml", '[target.aarch64-apple-darwin]\nlinker = ""\n'),
            ("ancestor", "../.cargo/config", "[target.'cfg(target_arch = \"aarch64\")']\nlinker = \"custom-linker\"\n"),
            ("cargo_home", "config.toml", '[target.aarch64-apple-darwin]\nlinker = "custom-linker"\n'),
            ("relative_cargo_home", "config", "[target.'cfg(target_os = \"macos\")']\nlinker = \"custom-linker\"\n"),
        )
        for location, relative_path, content in cases:
            with self.subTest(location=location, path=relative_path), tempfile.TemporaryDirectory() as directory:
                base = Path(directory)
                root = base / "repository"
                if location == "repo":
                    config_path = root / relative_path
                elif location == "ancestor":
                    config_path = base / ".cargo/config"
                elif location == "cargo_home":
                    config_path = root / "cargo-home" / relative_path
                else:
                    config_path = root / "relative-cargo-home" / relative_path
                config_path.parent.mkdir(parents=True, exist_ok=True)
                config_path.write_text(content, encoding="utf-8")
                cargo_home = {
                    "repo": str(base / "cargo-home"),
                    "ancestor": str(base / "cargo-home"),
                    "cargo_home": str(root / "cargo-home"),
                    "relative_cargo_home": "relative-cargo-home",
                }[location]
                with patch.object(macos_policy, "ROOT", root), patch.dict(EVIDENCE.os.environ, {
                    "HOME": str(base), "CARGO_HOME": cargo_home, "PATH": "/usr/bin",
                }, clear=True):
                    with self.assertRaisesRegex(EVIDENCE.EvidenceError, r"Cargo config target linker"):
                        collector_environment(Path(directory) / "isolated-cargo-target")

    def test_cargo_config_paths_include_profiles_and_links_overrides_reject(self) -> None:
        cases = (
            ("repo", "config.toml", 'paths = ["/tmp/modified-serde"]\n', r"Cargo config paths overrides"),
            ("ancestor", "config", "include = []\n", r"Cargo config includes"),
            ("cargo_home", "config.toml", "[profile.test]\ndebug-assertions = false\n", r"Cargo config profile overrides"),
            ("repo", "config.toml", '[build]\nwarnings = "allow"\n', r"Cargo config build.warnings override"),
            (
                "absolute_cargo_home", "config.toml",
                '[resolver]\nlockfile-path = "/tmp/other/Cargo.lock"\n',
                r"Cargo config resolver\.lockfile-path",
            ),
            (
                "relative_cargo_home", "config",
                "[target.aarch64-apple-darwin.ring_core_0_17_14_]\n"
                'rustc-link-lib = ["static=ring_core_0_17_14_"]\n',
                r"Cargo config target linker or links override",
            ),
            ("repo", "config.toml", '[alias]\nclippy = "--help"\n', r"Cargo config aliases for clippy/fmt"),
            ("cargo_home", "config", '[alias]\nfmt = "--help"\n', r"Cargo config aliases for clippy/fmt"),
        )
        for location, filename, content, expected_error in cases:
            with self.subTest(location=location), tempfile.TemporaryDirectory() as directory:
                base = Path(directory)
                root = base / "repository"
                config_parent = {
                    "repo": root / ".cargo",
                    "ancestor": base / ".cargo",
                    "cargo_home": root / "absolute-cargo-home",
                    "absolute_cargo_home": root / "other-absolute-cargo-home",
                    "relative_cargo_home": root / "relative-cargo-home",
                }[location]
                config_parent.mkdir(parents=True)
                (config_parent / filename).write_text(content, encoding="utf-8")
                cargo_home = {
                    "repo": str(base / "unused-cargo-home"),
                    "ancestor": str(base / "unused-cargo-home"),
                    "cargo_home": str(root / "absolute-cargo-home"),
                    "absolute_cargo_home": str(root / "other-absolute-cargo-home"),
                    "relative_cargo_home": "relative-cargo-home",
                }[location]
                with patch.object(macos_policy, "ROOT", root), patch.dict(EVIDENCE.os.environ, {
                    "HOME": str(base), "CARGO_HOME": cargo_home, "PATH": "/usr/bin",
                }, clear=True):
                    with self.assertRaisesRegex(EVIDENCE.EvidenceError, expected_error):
                        collector_environment(Path(directory) / "isolated-cargo-target")
