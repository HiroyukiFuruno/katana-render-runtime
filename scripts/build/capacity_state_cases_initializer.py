from __future__ import annotations

import json

from capacity_state_cases_base import CapacityStateCases
import cargo_capacity_guard as guard
import cargo_capacity_guard_state as capacity_state


class CapacityInitializerCases(CapacityStateCases):
    def test_ci_initializer_preserves_valid_existing_states_byte_for_byte(self) -> None:
        legacy = {
            "baseline_bytes": 100,
            "baseline_observed_at": 123.5,
            "target": str(self.target),
            "factor": 2.0,
            "metric": guard.CAPACITY_METRIC,
            "metric_version": guard.CAPACITY_METRIC_VERSION,
        }
        versioned = capacity_state.create_runner_measurement(
            self.root, self.target, 321, 456.5, 2.0
        )
        for name, state in (("legacy", legacy), ("versioned", versioned)):
            with self.subTest(name=name):
                encoded = (json.dumps(state, indent=1) + "\n").encode()
                self.bootstrap_state_path.write_bytes(encoded)
                result = self.run_initializer(CI="true", GITHUB_ACTIONS="true")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(self.bootstrap_state_path.read_bytes(), encoded)

    def test_ci_initializer_fails_closed_for_invalid_existing_state(self) -> None:
        invalid_states = (
            b'{"schema":"unknown","sentinel":"preserve"}\n',
            b'{"baseline_bytes":100,"target":"wrong-target"}\n',
        )
        for encoded in invalid_states:
            with self.subTest(encoded=encoded):
                self.bootstrap_state_path.write_bytes(encoded)
                result = self.run_initializer(CI="true", GITHUB_ACTIONS="true")
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(self.bootstrap_state_path.read_bytes(), encoded)
                self.bootstrap_state_path.unlink()

    def test_ci_initializer_rejects_uncalibrated_existing_states_and_preserves_bytes(self) -> None:
        states = (b"{}\n", b'{"target":"' + str(self.target).encode() + b'"}\n',
                  b'{"metric":"unique-inode-allocated-bytes"}\n')
        for encoded in states:
            with self.subTest(encoded=encoded):
                self.bootstrap_state_path.write_bytes(encoded)
                result = self.run_initializer(CI="true", GITHUB_ACTIONS="true")
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(self.bootstrap_state_path.read_bytes(), encoded)
                self.bootstrap_state_path.unlink()

    def test_ci_initializer_rejects_non_ci_before_creating_tmp(self) -> None:
        (self.root / "tmp").rmdir()

        for environment in ({}, {"CI": "true"}, {"GITHUB_ACTIONS": "true"},
                            {"CI": "false", "GITHUB_ACTIONS": "true"}):
            with self.subTest(environment=environment):
                result = self.run_initializer(**environment)
                self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.root / "tmp").exists())

    def test_ci_initializer_rejects_missing_or_changed_policy_without_state_write(self) -> None:
        cases = ("missing", "changed")
        for case in cases:
            with self.subTest(case=case):
                if case == "missing":
                    self.policy_path.unlink()
                else:
                    self.write_policy(factor=3.0)
                result = self.run_initializer(CI="true", GITHUB_ACTIONS="true")
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(self.bootstrap_state_path.exists())
                if case == "missing":
                    self.write_policy()

    def test_ci_initializer_rejects_symlink_tmp_and_state(self) -> None:
        temporary = self.root / "tmp"
        temporary.rmdir()
        target_tmp = self.root / "other-tmp"
        target_tmp.mkdir()
        temporary.symlink_to(target_tmp, target_is_directory=True)
        result = self.run_initializer(CI="true", GITHUB_ACTIONS="true")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((target_tmp / ".cargo-capacity-guard-v2.json").exists())

        temporary.unlink()
        temporary.mkdir()
        state_target = self.root / "state-target.json"
        state_target.write_text("{}", encoding="utf-8")
        self.bootstrap_state_path.symlink_to(state_target)
        result = self.run_initializer(CI="true", GITHUB_ACTIONS="true")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(state_target.read_text(encoding="utf-8"), "{}")

    def test_ci_initializer_rejects_non_directory_tmp(self) -> None:
        temporary = self.root / "tmp"
        temporary.rmdir()
        temporary.write_text("not a directory", encoding="utf-8")

        result = self.run_initializer(CI="true", GITHUB_ACTIONS="true")

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(temporary.read_text(encoding="utf-8"), "not a directory")

    def test_ci_initializer_rejects_stale_temporary_write_path(self) -> None:
        write_path = self.bootstrap_state_path.with_suffix(".json.tmp")
        encoded = b"retain this temporary file"
        write_path.write_bytes(encoded)

        result = self.run_initializer(CI="true", GITHUB_ACTIONS="true")

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(write_path.read_bytes(), encoded)
        self.assertFalse(self.bootstrap_state_path.exists())
