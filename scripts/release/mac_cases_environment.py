from __future__ import annotations

from pathlib import Path
from unittest.mock import patch
import json
import macos_host
import macos_policy
import subprocess
import tempfile

from mac_fixture_api import EVIDENCE
from mac_fixture_base import EvidenceCase
from mac_fixture_collector import collector_environment


class EnvironmentEvidenceTest(EvidenceCase):
    def test_collector_environment_forces_native_target_over_environment_and_config(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            config_dir = Path(directory) / ".cargo"
            config_dir.mkdir()
            (config_dir / "config.toml").write_text(
                'paths = []\n'
                '[build]\njobs = 2\ntarget-dir = "target-cache"\n'
                'target = "x86_64-apple-darwin"\nrustc = "alternate-rustc"\n'
                'rustc-wrapper = "compiler-wrapper"\nrustc-workspace-wrapper = "workspace-wrapper"\n'
                '[target.aarch64-apple-darwin]\nrunner = "/usr/bin/true"\n'
                'rustflags = ["--cfg", "local_config"]\n',
                encoding="utf-8",
            )
            with patch.object(macos_policy, "ROOT", Path(directory)), patch.object(
                macos_host, "detect_java_home", return_value="/validated/JDK25",
            ), patch.dict(EVIDENCE.os.environ, {
                "CARGO": "true",
                "CARGO_BUILD_TARGET": "x86_64-apple-darwin",
                "RTK": "true",
                "RUSTFLAGS": "--target=x86_64-apple-darwin",
                "CARGO_ENCODED_RUSTFLAGS": "--target=x86_64-apple-darwin",
                "CARGO_BUILD_RUSTFLAGS": "--target=x86_64-apple-darwin",
                "CARGO_TARGET_DIR": "/tmp/cargo-target-cache",
                "BUN_INSTALL_CACHE_DIR": "/tmp/bun-cache",
                "HOME": directory,
                "CARGO_HOME": str(Path(directory) / "cargo-home"),
            }, clear=True):
                cargo_target_dir = Path(directory) / "isolated-cargo-target"
                environment = collector_environment(cargo_target_dir)
            self.assertEqual(environment["CARGO"], "cargo")
            self.assertEqual(environment["RTK"], "")
            self.assertEqual(environment["CARGO_BUILD_TARGET"], "aarch64-apple-darwin")
            self.assertEqual(environment["RUSTFLAGS"], "-D warnings")
            self.assertEqual(environment["CARGO_ENCODED_RUSTFLAGS"], "-D\x1fwarnings")
            self.assertEqual(environment["CARGO_BUILD_RUSTFLAGS"], "-D warnings")
            self.assertEqual(environment["RUSTC"], "rustc")
            self.assertEqual(environment["CARGO_BUILD_RUSTC"], "rustc")
            self.assertEqual(environment["RUSTC_WRAPPER"], "")
            self.assertEqual(environment["CARGO_BUILD_RUSTC_WRAPPER"], "")
            self.assertEqual(environment["RUSTC_WORKSPACE_WRAPPER"], "")
            self.assertEqual(environment["CARGO_BUILD_RUSTC_WORKSPACE_WRAPPER"], "")
            self.assertEqual(environment["CARGO_TARGET_AARCH64_APPLE_DARWIN_RUNNER"], "/usr/bin/env")
            self.assertEqual(environment["CARGO_TARGET_DIR"], str(cargo_target_dir))
            self.assertEqual(environment["CARGO_HOME"], str(Path(directory) / "evidence-cargo-home"))
            self.assertEqual(environment["BUN_INSTALL_CACHE_DIR"], str(Path(directory) / "evidence-bun-cache"))
            self.assertIn('target = "x86_64-apple-darwin"', (config_dir / "config.toml").read_text())
            self.assertIn('runner = "/usr/bin/true"', (config_dir / "config.toml").read_text())
            with patch.dict(EVIDENCE.os.environ, {"CARGO_TARGET_AARCH64_APPLE_DARWIN_LINKER": "cross-linker"}, clear=True):
                with self.assertRaisesRegex(EVIDENCE.EvidenceError, "custom Rust compiler or target linker"):
                    collector_environment(Path(directory) / "isolated-cargo-target")
            with patch.dict(EVIDENCE.os.environ, {"CARGO_BUILD_RUSTC_WRAPPER": "compiler-wrapper"}, clear=True):
                with self.assertRaisesRegex(EVIDENCE.EvidenceError, "custom Rust compiler or target linker"):
                    collector_environment(Path(directory) / "isolated-cargo-target")

    def test_command_environment_drops_inherited_runtime_overrides_for_child(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            hostile = {
                "JAVA_HOME": "/wrong/jdk", "JAVA_TOOL_OPTIONS": "-Dwrong=true",
                "JDK_JAVA_OPTIONS": "-Dwrong=true", "_JAVA_OPTIONS": "-Dwrong=true",
                "KRR_PLANTUML_JVM": "/wrong/java", "KDR_PLANTUML_JVM": "/wrong/java",
                "KRR_PLANTUML_JAR": "/wrong/plantuml.jar", "PLANTUML_JAR": "/wrong/plantuml.jar",
                "KRR_PLANTUML_CACHE_DIR": "/wrong/cache", "KDR_PLANTUML_CACHE_DIR": "/wrong/cache",
                "MERMAID_JS": "/wrong/mermaid.js", "DRAWIO_JS": "/wrong/drawio.js",
                "MATHJAX_JS": "/wrong/mathjax.js", "DYLD_LIBRARY_PATH": "/wrong",
                "DYLD_INSERT_LIBRARIES": "/wrong", "LD_PRELOAD": "/wrong",
                "LD_LIBRARY_PATH": "/wrong", "BASH_ENV": "/wrong/bashrc", "ENV": "/wrong/env",
                "PYTHONPATH": "/wrong/python", "BUN_INSTALL": "/wrong/bun",
                "BUN_INSTALL_CACHE_DIR": "/wrong/bun-cache",
                "NODE_OPTIONS": "--require=/wrong.js", "JOBS": "99", "KRR_BIN": "/wrong/krr",
                "XDG_CACHE_HOME": "/wrong/cache", "CARGO": "true", "RTK": "true",
                "CARGO_ALIAS_CLIPPY": "--help", "CARGO_ALIAS_FMT": "--help",
                "RUSTFLAGS": "--cfg wrong",
            }
            safe = {
                "PATH": EVIDENCE.os.environ.get("PATH", "/usr/bin"),
                "HOME": directory, "TMPDIR": directory, "CARGO_HOME": str(Path(directory) / "cargo-home"),
                "RUSTUP_HOME": str(Path(directory) / "rustup"), "LANG": "C", "TERM": "dumb",
                **hostile,
            }
            with patch.object(macos_policy, "ROOT", Path(directory)), patch.object(
                macos_host, "detect_java_home", return_value="/validated/JDK25",
            ), patch.dict(EVIDENCE.os.environ, safe, clear=True):
                environment = collector_environment(Path(directory) / "isolated-cargo-target")
            probe = (
                "import os,json; print(json.dumps({k:v for k,v in os.environ.items() "
                "if k in ('JAVA_HOME','JAVA_TOOL_OPTIONS','JDK_JAVA_OPTIONS','_JAVA_OPTIONS',"
                "'KRR_PLANTUML_JVM','KDR_PLANTUML_JVM','MERMAID_JS','DRAWIO_JS','MATHJAX_JS',"
                "'DYLD_LIBRARY_PATH','LD_PRELOAD','BASH_ENV','ENV','PYTHONPATH','NODE_OPTIONS',"
                "'CARGO','RTK','RUSTFLAGS','CARGO_BUILD_TARGET','CARGO_TARGET_DIR','CARGO_HOME',"
                "'BUN_INSTALL_CACHE_DIR')}))"
            )
            child = subprocess.run(
                [EVIDENCE.sys.executable, "-c", probe], env=environment,
                text=True, capture_output=True, check=True,
            )
            observed = json.loads(child.stdout)
            forced = {
                "CARGO": "cargo", "RTK": "", "RUSTFLAGS": "-D warnings",
                "CARGO_TARGET_DIR": str(Path(directory) / "isolated-cargo-target"),
                "CARGO_HOME": str(Path(directory) / "evidence-cargo-home"),
                "BUN_INSTALL_CACHE_DIR": str(Path(directory) / "evidence-bun-cache"),
            }
            for name in hostile.keys() - forced.keys():
                self.assertNotIn(name, environment, name)
                self.assertNotIn(name, observed, name)
            for name, value in forced.items():
                self.assertEqual(environment[name], value)
                self.assertEqual(observed[name], value)
            self.assertNotIn("JAVA_HOME", environment)
            self.assertNotIn("JAVA_HOME", observed)
            self.assertEqual(observed["CARGO_BUILD_TARGET"], "aarch64-apple-darwin")
            self.assertEqual(environment["CARGO_HOME"], str(Path(directory) / "evidence-cargo-home"))

    def test_lint_child_environment_uses_guarded_root_target_without_compiler_selectors(self) -> None:
        selectors = set(EVIDENCE.LINT_CHILD_ENVIRONMENT_POLICY["unset"])
        base = {
            "PATH": "/trusted/bin:/usr/bin",
            "HOME": "/trusted/home",
            "RUSTUP_HOME": "/trusted/rustup",
            "CARGO_HOME": "/isolated/cargo-home",
            "CARGO_TARGET_DIR": "/isolated/target",
            "RUSTFLAGS": "-D warnings",
            **{name: "bound-value" for name in selectors},
        }
        original = dict(base)

        with patch.object(macos_policy, "ROOT", Path("/repo")):
            lint_environment = EVIDENCE.command_environment_for("lint", base)
            biome_environment = EVIDENCE.command_environment_for("typescript-lint", base)
            other_environment = EVIDENCE.command_environment_for("rust-check", base)

        self.assertEqual(base, original)
        self.assertIsNot(lint_environment, base)
        self.assertEqual(biome_environment, lint_environment)
        self.assertIsNot(biome_environment, lint_environment)
        self.assertEqual(lint_environment["PATH"], base["PATH"])
        self.assertEqual(lint_environment["HOME"], base["HOME"])
        self.assertEqual(lint_environment["RUSTUP_HOME"], base["RUSTUP_HOME"])
        self.assertEqual(lint_environment["CARGO_HOME"], base["CARGO_HOME"])
        self.assertEqual(lint_environment["CARGO_TARGET_DIR"], "/repo/target")
        self.assertEqual(lint_environment["RUSTFLAGS"], "-D warnings")
        self.assertTrue(selectors.isdisjoint(lint_environment))
        self.assertEqual(other_environment, original)
        with self.assertRaisesRegex(EVIDENCE.EvidenceError, "unknown local evidence command"):
            EVIDENCE.command_environment_for("unreviewed-command", base)
