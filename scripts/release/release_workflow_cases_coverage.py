from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import call, patch

import repair_cached_v8
from release_workflow_cases_base import ReleaseWorkflowContractBase


class ReleaseWorkflowCoverageTest(ReleaseWorkflowContractBase):
    def test_ubuntu_coverage_owns_unit_tests_without_manual_cache_purges(self) -> None:
        unit_step = self.workflow_step(self.ci, "Run tests")
        self.assertIn("if: matrix.os != 'ubuntu-latest'", unit_step)
        self.assertIn("run: just unit-test", unit_step)
        coverage_step = self.workflow_step(self.ci, "Run coverage")
        self.assertIn("if: matrix.os == 'ubuntu-latest'", coverage_step)
        self.assertTrue(coverage_step.rstrip().endswith("just coverage"))
        self.assertIn("timeout-minutes: 45", coverage_step)

        self.assertIn("uses: Swatinem/rust-cache@d1527c8f67ef9af357290475d4af4b0fab8f12e0", self.ci)
        cache = self.workflow_step(self.ci, "Cache Rust build outputs")
        self.assertNotIn("if: matrix.os != 'ubuntu-latest'", cache)
        self.assertIn("shared-key: ci-v2-${{ matrix.os }}-stable-default", cache)
        for platform in ("linux64", "mac-arm64", "win64"):
            self.assertIn(f"platform: {platform}", self.ci)
        self.assertIn("- {os: macos-latest, platform: mac-arm64", self.ci)
        self.assertNotIn("platform: mac-x64", self.ci)
        self.assertNotIn("os: macos-15-intel", self.ci)
        self.assertNotRegex(self.ci, r"rm\s+-rf\s+(?:\S*/)?target(?:/|\s|$)")

        for name in (
            "Free Ubuntu build space before coverage",
            "Free Ubuntu build space after coverage",
        ):
            self.assertNotIn(f"- name: {name}", self.ci)
        for step_name in (
            "Run coverage",
            "Record Ubuntu build disk usage after coverage",
        ):
            step = self.workflow_step(self.ci, step_name)
            self.assertIn("df -h .", step)
            self.assertIn("du -sh target", step)
        self.assertIn(
            "if: matrix.os == 'ubuntu-latest' && always()",
            self.workflow_step(
                self.ci, "Record Ubuntu build disk usage after coverage"
            ),
        )
        record = self.workflow_step(self.ci, "Record immutable PR base evidence")
        upload = self.workflow_step(self.ci, "Upload immutable PR base evidence")
        for evidence_step in (record, upload):
            self.assertIn("github.event_name == 'pull_request'", evidence_step)
            self.assertIn("matrix.os == 'ubuntu-latest'", evidence_step)
            self.assertIn("success()", evidence_step)
            self.assertIn("job.status == 'success'", evidence_step)
        self.assertLess(
            self.ci.index("Record immutable PR base evidence"),
            self.ci.index("Upload immutable PR base evidence"),
        )

    def test_ubuntu_repairs_only_a_missing_cached_v8_archive_before_first_cargo_link(
        self,
    ) -> None:
        call = "run: python3 -B scripts/release/repair_cached_v8.py"
        for workflow, cache, following, condition in (
            (self.ci, "Cache Rust build outputs", "Check Rust types", "matrix.os == 'ubuntu-latest'"),
            (self.ci, "Cache cargo", "Release preflight checks", "startsWith(github.head_ref, 'release/v')"),
            (self.preflight, "Cache cargo", "Release check", "github.event_name == 'workflow_dispatch'"),
            (self.release, "Cache Rust build outputs", "Verify published renderer provenance and dependency graph", ""),
        ):
            start = workflow.index("- name: " + cache + "\n")
            end = workflow.index("- name: " + following + "\n", start)
            section = workflow[start:end]
            self.assertEqual(section.count(call), 1)
            name = "Repair cached V8 archive on Ubuntu"
            repair = self.workflow_step(section, name)
            self.assertIn(call, repair)
            if condition:
                self.assertIn(f"if: {condition}", repair)
            else:
                self.assertNotIn("if:", repair)
            self.assertNotIn("rm -rf", repair)

    def test_ubuntu_v8_repair_cleans_only_targets_with_missing_or_empty_archives(
        self,
    ) -> None:
        targets = ("target", "target/llvm-cov-target", "target/package/katana-render-runtime-0.4.27/target")
        valid = ("archive", "binding")
        missing_archive = (None, "binding")
        empty_archive = ("", "binding")
        missing_binding = ("archive", None)
        empty_binding = ("archive", "")
        cases = (
            (valid, valid, valid),
            (missing_archive, valid, valid),
            (valid, missing_archive, valid),
            (valid, empty_archive, valid),
            (empty_archive, valid, valid),
            (missing_archive, missing_archive, valid),
            (empty_archive, missing_archive, valid),
            (missing_archive, empty_archive, valid),
            (missing_binding, valid, valid),
            (valid, empty_binding, valid),
            (missing_archive, empty_binding, valid),
            (empty_archive, missing_binding, valid),
            (valid, valid, missing_binding),
            (valid, valid, empty_archive),
            (valid, valid, (None, None)),
        )
        for states in cases:
            with self.subTest(states=states), tempfile.TemporaryDirectory() as directory:
                root = Path(directory).resolve()
                (root / "Cargo.toml").write_text('[workspace.package]\nversion = "0.4.27"\n')
                expected_calls: list[list[str]] = []
                for name, values in zip(targets, states, strict=True):
                    profile = root / name / "debug"
                    (profile / ".fingerprint").mkdir(parents=True)
                    outputs = (
                        "obj/librusty_v8.a",
                        "src-binding/src_binding_release_x86_64-unknown-linux-gnu.rs",
                    )
                    for path, value in zip(outputs, values, strict=True):
                        if value is not None:
                            output = profile / "gn_out" / path
                            output.parent.mkdir(parents=True, exist_ok=True)
                            output.write_text(value)
                    if values != valid:
                        expected_calls.append(["cargo", "clean", "--target-dir", name, "-p", "katana-js-runtime"])

                with patch.object(subprocess, "run", autospec=True) as run:
                    repair_cached_v8.repair(root)
                self.assertEqual(run.call_args_list, [call(args, cwd=root, check=True) for args in expected_calls])

    def test_ubuntu_repairs_the_selected_profile_without_invalidating_healthy_profiles(self) -> None:
        for target, name in (
            ("target", "release"),
            ("target/llvm-cov-target", "krr-coverage"),
            ("target/llvm-cov-performance-candidate", "krr-coverage"),
        ):
            with self.subTest(target=target), tempfile.TemporaryDirectory() as directory:
                root = Path(directory).resolve()
                (root / "Cargo.toml").write_text('[workspace.package]\nversion = "0.4.27"\n')
                output = root / target / name / "gn_out"
                binding = output / "src-binding/src_binding_release_x86_64-unknown-linux-gnu.rs"
                archive = output / "obj/librusty_v8.a"
                for resource in (archive, binding):
                    resource.parent.mkdir(parents=True)
                    resource.write_bytes(b"valid")
                with patch.object(subprocess, "run", autospec=True) as run:
                    repair_cached_v8.repair(root)
                    run.assert_not_called()
                    binding.unlink()
                    repair_cached_v8.repair(root)
                    run.assert_called_once_with(
                        ["cargo", "clean", "--target-dir", target, "-p", "katana-js-runtime", "--profile", name],
                        cwd=root, check=True,
                    )

    def test_cold_v8_cache_needs_no_cleanup_and_clean_errors_are_propagated(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            (root / "Cargo.toml").write_text('[workspace.package]\nversion = "0.4.27"\n')
            script = Path(__file__).with_name("repair_cached_v8.py").resolve()
            subprocess.run([sys.executable, "-B", str(script)], cwd=root, check=True)
            (root / "target/debug/.fingerprint").mkdir(parents=True)
            failure = subprocess.CalledProcessError(1, ["cargo", "clean"])
            with patch.object(subprocess, "run", side_effect=failure), self.assertRaises(subprocess.CalledProcessError):
                repair_cached_v8.repair(root)

    def test_coverage_identity_environment_is_exported_from_shared_justfile(self) -> None:
        definitions = [
            line.strip()
            for line in self.justfile.splitlines()
            if line.strip().startswith((
                "export TEST_THREADS :=",
                "export CARGO_BUILD_JOBS :=",
                "export CARGO :=",
            ))
        ]
        self.assertEqual(
            definitions,
            [
                'export TEST_THREADS := env_var_or_default("TEST_THREADS", "2")',
                "export CARGO_BUILD_JOBS := JOBS",
                'export CARGO := env_var_or_default("CARGO", RTK_PROXY_CMD + "cargo")',
            ],
        )
