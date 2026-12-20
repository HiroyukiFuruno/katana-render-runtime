from __future__ import annotations

import math
from proof_performance_evidence_test_fixture import PerformanceEvidenceTestFixture
from performance_json_fixture import _set_policy_test_field
from performance_json_fixture import add_cold_open_tail
from performance_gate_fixture import gate
from performance_json_fixture import json_object
from performance_json_fixture import json_object_at


class PerformanceEvidenceTestZeroFullYTimeCases(PerformanceEvidenceTestFixture):
    def test_zero_full_y_time_rejects_missing_proof_and_invalid_elapsed(self) -> None:
        viewport = {"width": 1280, "height": 900, "scale": 1}
        full_y = {
            "elapsed_ms": 0,
            "peak_rss_bytes": 1,
            "actual_bottom": True,
            "scroll_steps": 0,
            "max_scroll": 0,
            "final_scroll_y": 0,
            "max_frame_elapsed_ms": 0,
            "frame": {
                "scroll_y": 0,
                "content_height": 900,
                "viewport": viewport,
            },
        }
        sample = {"viewport": viewport, "phases": {"full_y": full_y}}
        self.assertEqual(
            gate._phase_sample(sample, "full_y"),
            (0.0, 1.0),
        )
        for field in (
            "actual_bottom",
            "scroll_steps",
            "max_scroll",
            "final_scroll_y",
            "max_frame_elapsed_ms",
        ):
            incomplete = {key: value for key, value in full_y.items() if key != field}
            with self.subTest(missing_proof=field), self.assertRaisesRegex(
                ValueError, "must be finite and positive"
            ):
                gate._phase_sample({"viewport": viewport, "phases": {"full_y": incomplete}}, "full_y")
        incomplete_frame = {**full_y, "frame": {}}
        with self.assertRaisesRegex(ValueError, "must be finite and positive"):
            gate._phase_sample(
                {"viewport": viewport, "phases": {"full_y": incomplete_frame}}, "full_y"
            )
        base_frame = json_object(full_y["frame"])
        mismatched_frame = {
            **full_y,
            "frame": {
                **base_frame,
                "viewport": {"width": 1279, "height": 900, "scale": 1},
            },
        }
        with self.assertRaisesRegex(ValueError, "must be finite and positive"):
            gate._phase_sample(
                {"viewport": viewport, "phases": {"full_y": mismatched_frame}}, "full_y"
            )
        too_tall_frame = {
            **full_y,
            "frame": {**base_frame, "content_height": 901},
        }
        with self.assertRaisesRegex(ValueError, "must be finite and positive"):
            gate._phase_sample(
                {"viewport": viewport, "phases": {"full_y": too_tall_frame}}, "full_y"
            )
        for content_height in (0, -1, math.nan, math.inf, True, None):
            invalid_frame = {**full_y, "frame": {**base_frame, "content_height": content_height}}
            with self.subTest(content_height=content_height), self.assertRaisesRegex(
                ValueError, "must be finite and positive"
            ):
                gate._phase_sample(
                    {"viewport": viewport, "phases": {"full_y": invalid_frame}}, "full_y"
                )

        for key, invalid_viewport_value in (("height", 0), ("scale", 0), ("scale", math.inf)):
            invalid_viewport = {**viewport, key: invalid_viewport_value}
            invalid_frame = {**full_y, "frame": {**base_frame, "viewport": invalid_viewport}}
            with self.subTest(viewport_field=key), self.assertRaisesRegex(
                ValueError, "must be finite and positive"
            ):
                gate._phase_sample(
                    {"viewport": invalid_viewport, "phases": {"full_y": invalid_frame}},
                    "full_y",
                )

        for elapsed in (-1, math.nan, math.inf, True, None):
            invalid = {**full_y, "elapsed_ms": elapsed}
            expected_error = (
                "must be numeric"
                if elapsed is True or elapsed is None
                else "must be finite and positive"
            )
            with self.subTest(elapsed_ms=elapsed), self.assertRaisesRegex(
                ValueError, expected_error
            ):
                gate._phase_sample(
                    {"viewport": viewport, "phases": {"full_y": invalid}}, "full_y"
                )

    def test_p95_only_regression_is_rejected(self) -> None:
        path = self.bundle / "0/reports/candidate-4.json"
        self.mutate_report(path, add_cold_open_tail)
        self.reaggregate(0)
        result = gate.read_json(self.result_paths[0])
        delta = result["policy"]["aggregate"]["comparison"]["cold_open"]
        self.assertEqual(delta["elapsed_ms_delta_median"], 0)
        self.assertGreater(delta["elapsed_ms_delta_p95"], 0)
        gate._verify_legacy_diagnostic(self.bundle, self.root)

    def test_false_policy_flag_fails(self) -> None:
        self.mutate_json(
            self.result_paths[0],
            lambda value: json_object_at(value, "policy").update(policyPass=False),
        )
        self.reject()

    def test_policy_version_fails_when_corrupted(self) -> None:
        self.mutate_json(
            self.result_paths[0],
            lambda value: json_object_at(value, "policy").update(version="wrong"),
        )
        self.reject()

    def test_policy_method_fails_when_corrupted(self) -> None:
        self.mutate_json(
            self.result_paths[0],
            lambda value: _set_policy_test_field(value, "method", "wrong"),
        )
        self.reject()

    def test_policy_family_alpha_fails_when_corrupted(self) -> None:
        self.mutate_json(
            self.result_paths[0],
            lambda value: json_object_at(value, "policy").update(comparisonAlpha=0.05),
        )
        self.reject()
