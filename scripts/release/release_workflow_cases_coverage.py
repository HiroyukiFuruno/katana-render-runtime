from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path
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
        repair = self.workflow_step(self.ci, "Repair cached V8 archive on Ubuntu")
        self.assertIn("if: matrix.os == 'ubuntu-latest'", repair)
        script = self.workflow_script(self.ci, "Repair cached V8 archive on Ubuntu")
        self.assertIn("for target_dir in target target/llvm-cov-target; do", script)
        self.assertIn(
            'if [ ! -s "$target_dir/debug/gn_out/obj/librusty_v8.a" ]', script
        )
        self.assertIn('cargo clean --target-dir "$target_dir" -p katana-js-runtime', script)
        self.assertNotIn("rm -rf", repair)
        self.assertLess(
            self.ci.index("Repair cached V8 archive on Ubuntu"),
            self.ci.index("Check Rust types"),
        )

    def test_ubuntu_v8_repair_cleans_only_targets_with_missing_or_empty_archives(
        self,
    ) -> None:
        script = self.workflow_script(self.ci, "Repair cached V8 archive on Ubuntu")
        debug_cleanup = ["clean --target-dir target -p katana-js-runtime"]
        coverage_cleanup = [
            "clean --target-dir target/llvm-cov-target -p katana-js-runtime"
        ]
        cases: tuple[tuple[tuple[str, ...], str | None, list[str]], ...] = (
            ((), None, []),
            (("target",), None, debug_cleanup),
            (("target/llvm-cov-target",), None, coverage_cleanup),
            ((), "target/llvm-cov-target", coverage_cleanup),
            ((), "target", debug_cleanup),
            (("target", "target/llvm-cov-target"), None, debug_cleanup + coverage_cleanup),
            (("target/llvm-cov-target",), "target", debug_cleanup + coverage_cleanup),
            (("target",), "target/llvm-cov-target", debug_cleanup + coverage_cleanup),
        )
        for missing_targets, empty_target, expected_calls in cases:
            with self.subTest(missing_targets=missing_targets, empty_target=empty_target):
                with tempfile.TemporaryDirectory() as directory:
                    root = Path(directory)
                    for target_dir in ("target", "target/llvm-cov-target"):
                        archive = root / target_dir / "debug/gn_out/obj/librusty_v8.a"
                        if target_dir not in missing_targets:
                            archive.parent.mkdir(parents=True, exist_ok=True)
                            archive.write_bytes(
                                b"" if target_dir == empty_target else b"archive"
                            )

                    binary_dir = root / "bin"
                    binary_dir.mkdir()
                    cargo = binary_dir / "cargo"
                    cargo.write_text(
                        '#!/bin/sh\nprintf \'%s\\n\' "$*" >> "$CARGO_CALL_LOG"\n',
                        encoding="utf-8",
                    )
                    cargo.chmod(0o755)
                    call_log = root / "cargo-calls.log"
                    environment = os.environ.copy()
                    environment["PATH"] = f"{binary_dir}:{environment['PATH']}"
                    environment["CARGO_CALL_LOG"] = str(call_log)

                    subprocess.run(
                        ["bash", "-euo", "pipefail", "-c", script],
                        cwd=root,
                        env=environment,
                        check=True,
                        capture_output=True,
                        text=True,
                    )

                    calls = (
                        call_log.read_text(encoding="utf-8").splitlines()
                        if call_log.exists()
                        else []
                    )
                    self.assertEqual(calls, expected_calls)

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
