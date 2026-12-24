"""使い捨て検証の設定、出力保護、ツール未導入時の回帰。"""
from __future__ import annotations

import os
import subprocess
import unittest
from unittest.mock import patch

import managed_output_cleanup as cleanup
from managed_output_fixture import ManagedOutputFixture
import managed_scratch_cargo as cargo
from managed_validation_output import run_managed

COMMAND = ["rtk", "proxy", "just", "--command", "cargo", "check", "--locked"]


class ScratchCargoTest(unittest.TestCase):
    def setUp(self) -> None:
        super().setUp()
        self.fixture = ManagedOutputFixture(self)
        self.target = self.fixture.root / "tmp/validation-scratch/test"
        self.clean = patch.dict(os.environ, {"PATH": os.environ["PATH"]}, clear=True)
        self.clean.start()
        self.addCleanup(self.clean.stop)

    def scratch_settings(self, command: list[str]) -> dict[str, str]:
        return cargo.scratch_environment("scratch", self.fixture.root, self.target, command)

    def test_explicit_output_is_never_overwritten(self) -> None:
        for key in ("CARGO_TARGET_DIR", "CARGO_BUILD_TARGET_DIR", "CARGO_BUILD_BUILD_DIR"):
            with self.subTest(key=key), patch.dict(os.environ, {key: "reserved"}):
                with self.assertRaisesRegex(ValueError, "owns the target directory"):
                    self.scratch_settings(COMMAND)
                self.assertEqual(os.environ[key], "reserved")
        for flag in ("--target-dir=reserved", "--build-dir", "--config"):
            with self.subTest(flag=flag), self.assertRaises(ValueError):
                self.scratch_settings([*COMMAND, flag])
        self.assertFalse(self.target.exists())

    def test_missing_validation_package_keeps_regular_cargo_and_its_wrapper(self) -> None:
        with patch.dict(os.environ, {"RUSTC_WRAPPER": "mine"}):
            actual = self.scratch_settings(COMMAND)
        self.assertEqual(actual["RUSTC_WRAPPER"], "mine")
        self.assertEqual(actual["CARGO_TARGET_DIR"], str(self.target))
        self.assertEqual(actual["CARGO_BUILD_TARGET_DIR"], str(self.target))
        self.assertEqual(actual["CARGO_BUILD_BUILD_DIR"], str(self.target / "build"))
        self.assertNotIn("SCCACHE_DIR", actual)

    def test_special_commands_do_not_activate_shared_cache(self) -> None:
        commands = [["cargo", "publish", "--locked"], ["cargo", "check"], ["just", "check"],
                    ["cargo", "llvm-cov", "--locked"], ["cargo", "bench", "--locked"]]
        for flag in ("--release", "--profile=prod", "--target", "--manifest-path", "--no-run"):
            commands.append([*COMMAND, flag])
        with patch.object(cargo, "_registry_cache") as cache:
            for command in commands:
                self.scratch_settings(command)
            for key in ("CI", "GITHUB_ACTIONS", "CARGO_LLVM_COV_TARGET_DIR",
                        "KRR_BUILD_RECEIPT", "LLVM_PROFILE_FILE"):
                with patch.dict(os.environ, {key: "enabled"}):
                    self.scratch_settings(COMMAND)
        cache.assert_not_called()

    @unittest.skipUnless(os.name == "posix", "POSIX sccache socket")
    def test_cache_policy_gets_original_settings_before_isolation(self) -> None:
        policy = {"RUSTC_WRAPPER": "registry-only", "SCCACHE_CACHE_SIZE": "4G"}
        with patch.object(cargo, "_registry_cache", return_value=policy) as cache:
            actual = self.scratch_settings(COMMAND)
        cache.assert_called_once()
        self.assertEqual(actual["RUSTC_WRAPPER"], "registry-only")
        self.assertNotIn("CARGO_TARGET_DIR", os.environ)

    @unittest.skipUnless(os.name == "posix", "POSIX lease and file descriptors")
    def test_lease_recovered_when_starting_child_fails(self) -> None:
        status = run_managed("scratch", self.target, [str(self.fixture.root / "missing")],
                             self.fixture.root, scratch_cargo=True)
        self.assertEqual(status, 127)
        self.assertEqual(list(self.target.parent.iterdir()), [])

    def test_last_user_releases_output_during_recheck(self) -> None:
        self.target.mkdir(parents=True)
        results = [subprocess.CompletedProcess([], 1, b"123\n", b""),
                   subprocess.CompletedProcess([], 0, b"123", b""),
                   subprocess.CompletedProcess([], 1, b"", b"")]
        with patch.object(subprocess, "run", side_effect=results) as inspect:
            cleanup._check_cargo_output(self.target, {})
        self.assertEqual(inspect.call_count, 3)

    def test_unverified_or_changed_output_is_preserved(self) -> None:
        self.target.mkdir(parents=True)
        info: dict[str, object] = {}
        for result in (subprocess.CompletedProcess([], 1, b"", b"denied"),
                       subprocess.CompletedProcess([], 1, b"456\n", b""),
                       subprocess.CompletedProcess([], 0, b"123", b"")):
            with patch.object(subprocess, "run", return_value=result), self.assertRaises(ValueError):
                cleanup._check_cargo_output(self.target, info)
        self.target.rename(self.target.with_name("original"))
        self.target.mkdir()
        with self.assertRaisesRegex(ValueError, "identity changed"):
            cleanup._check_cargo_output(self.target, info)
        self.assertTrue(self.target.is_dir())
