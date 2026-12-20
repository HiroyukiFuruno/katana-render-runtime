from __future__ import annotations

import json
from pathlib import Path

import cargo_capacity_guard as guard
import cargo_capacity_guard_state as capacity_state
from capacity_state_cases_base import CapacityStateCases


class CapacityStateInspectionCases(CapacityStateCases):
    def test_inspect_accepts_valid_runner_measurement(self) -> None:
        state = capacity_state.create_runner_measurement(
            self.root, self.target, 100, 123.5, 2.0
        )
        self.write_state(state)

        report = self.inspect()

        self.assertEqual(report["baseline_bytes"], 100)
        self.assertEqual(report["threshold_bytes"], 200.0)

    def test_inspect_accepts_runner_measurement_for_contained_custom_target(self) -> None:
        custom_target = self.root / "build-output"
        custom_target.mkdir()
        (custom_target / "fixture.bin").write_bytes(b"custom target data")
        state = capacity_state.create_runner_measurement(
            self.root, custom_target, 321, 123.5, 2.0
        )
        self.write_state(state)

        report = guard.inspect(self.root, custom_target, self.state_path, 2.0)

        self.assertEqual(report["baseline_bytes"], 321)
        self.assertEqual(report["threshold_bytes"], 642.0)

    def test_inspect_keeps_runner_baseline_after_target_tree_is_removed(self) -> None:
        state = capacity_state.create_runner_measurement(
            self.root, self.target, 100, 123.5, 2.0
        )
        self.write_state(state)
        saved_state = self.state_path.read_text(encoding="utf-8")
        (self.target / "fixture.bin").unlink()
        self.target.rmdir()

        report = self.inspect()

        self.assertEqual(report["baseline_bytes"], 100)
        self.assertEqual(report["current_bytes"], 0)
        self.assertEqual(self.state_path.read_text(encoding="utf-8"), saved_state)

    def test_inspect_rejects_unknown_schema_and_downgrade_marker(self) -> None:
        valid = capacity_state.create_runner_measurement(
            self.root, self.target, 100, 123.5, 2.0
        )
        for variation in ("unknown-schema", "missing-schema"):
            with self.subTest(variation=variation):
                altered = dict(valid)
                if variation == "unknown-schema":
                    altered["schema"] = "unknown"
                else:
                    del altered["schema"]
                self.write_state(altered)
                with self.assertRaisesRegex(RuntimeError, "invalid capacity state"):
                    self.inspect()

    def test_inspect_rejects_versioned_target_mismatch(self) -> None:
        state = capacity_state.create_runner_measurement(
            self.root, self.target, 100, 123.5, 2.0
        )
        state["target"] = str(self.root / "another-target")
        self.write_state(state)

        with self.assertRaisesRegex(RuntimeError, "invalid capacity state"):
            self.inspect()

    def test_inspect_accepts_ordinary_legacy_state(self) -> None:
        self.write_state({
            "baseline_bytes": 100,
            "baseline_observed_at": 123.5,
            "target": str(self.target),
            "factor": 2.0,
            "metric": guard.CAPACITY_METRIC,
            "metric_version": guard.CAPACITY_METRIC_VERSION,
        })

        report = self.inspect()

        self.assertEqual(report["baseline_bytes"], 100)
        self.assertEqual(report["threshold_bytes"], 200.0)

    def test_inspect_rejects_reference_without_trusted_policy(self) -> None:
        self.write_state({
            "schema": capacity_state.SCHEMA,
            "kind": "repository_reference",
            "target": str(self.target),
            "baseline_bytes": capacity_state.REFERENCE_BASELINE_BYTES,
            "factor": capacity_state.REFERENCE_FACTOR,
            "metric": capacity_state.METRIC,
            "metric_version": capacity_state.METRIC_VERSION,
            "baseline_observed_at": capacity_state.REFERENCE_OBSERVED_AT,
            "reference": {
                "policy": capacity_state.REFERENCE_POLICY,
                "sha256": "0" * 64,
                "id": capacity_state.REFERENCE_ID,
            },
        })

        with self.assertRaisesRegex(RuntimeError, "invalid capacity state"):
            self.inspect()

    def test_ci_initializer_creates_reference_from_policy(self) -> None:
        committed_policy = Path(__file__).with_name("capacity-reference.json")
        self.policy_path.write_bytes(committed_policy.read_bytes())
        (self.target / "fixture.bin").unlink()
        self.target.rmdir()

        result = self.run_initializer(CI="true", GITHUB_ACTIONS="true")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.target.exists())
        state = json.loads(self.bootstrap_state_path.read_text(encoding="utf-8"))
        self.assertEqual(state["kind"], "repository_reference")
        self.assertEqual(state["baseline_bytes"], capacity_state.REFERENCE_BASELINE_BYTES)
        self.assertEqual(state["baseline_observed_at"], capacity_state.REFERENCE_OBSERVED_AT)
        self.assertEqual(state["metric"], capacity_state.METRIC)
        self.assertEqual(state["reference"]["id"], capacity_state.REFERENCE_ID)
        self.assertNotIn("measured_bytes", state)

    def test_local_reference_preserves_legacy_state_and_its_identity(self) -> None:
        legacy = self.root / "tmp/.cargo-capacity-guard.json"
        legacy.write_bytes(b'{"baseline_bytes": 2363047936}\n')
        saved = (legacy.stat().st_ino, legacy.read_bytes())

        result = self.run_initializer("--repository-reference")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((legacy.stat().st_ino, legacy.read_bytes()), saved)
        report = guard.inspect(self.root, self.target, self.bootstrap_state_path, 2.0)
        self.assertEqual(report["threshold_bytes"], 15 * 1024**3)
