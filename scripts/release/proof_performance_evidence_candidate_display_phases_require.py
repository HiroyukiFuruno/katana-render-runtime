from __future__ import annotations

import json
import math
from proof_performance_evidence_test_fixture import PerformanceEvidenceTestFixture
from performance_gate_fixture import gate
from performance_json_fixture import json_array_at
from performance_json_fixture import json_object
from performance_json_fixture import json_object_at


class PerformanceEvidenceTestCandidateDisplayPhasesRequireCases(PerformanceEvidenceTestFixture):
    def test_candidate_display_phases_require_each_frame_under_three_seconds(self) -> None:
        candidate = next(path for path in self.report_paths[0] if path.name.startswith("candidate"))
        report = json_object(gate.read_json(candidate))
        expected = json_object(gate.read_json(self.expected_paths[0]))
        for phase in gate.DISPLAY_COMPLETION_PHASES:
            for sample in json_array_at(report, "samples"):
                measured = json_object_at(sample, "phases", phase)
                if phase in ("post_operation", "same_session_resize"):
                    measured = json_object(measured["measurement"])
                measured["elapsed_ms"] = 2999.999
            gate._validate_report(report, expected)
            measured = json_object_at(report, "samples", 0, "phases", phase)
            if phase in ("post_operation", "same_session_resize"):
                measured = json_object(measured["measurement"])
            measured["elapsed_ms"] = 3000
            with self.subTest(phase=phase), self.assertRaisesRegex(ValueError, "under 3000 ms"):
                gate._validate_report(report, expected)
            measured["elapsed_ms"] = 2999.999

    def test_candidate_full_y_max_frame_time_is_finite_nonnegative_and_under_three_seconds(self) -> None:
        candidate = next(path for path in self.report_paths[0] if path.name.startswith("candidate"))
        report = json_object(gate.read_json(candidate))
        expected = json_object(gate.read_json(self.expected_paths[0]))
        samples = json_array_at(report, "samples")
        for sample in samples:
            json_object_at(sample, "phases", "full_y")["max_frame_elapsed_ms"] = 2999.999
        gate._validate_report(report, expected)
        measured = json_object_at(report, "samples", 0, "phases", "full_y")
        measured["max_frame_elapsed_ms"] = 0
        gate._validate_report(report, expected)
        for elapsed in (3000, -1, math.nan, math.inf, True, None):
            measured["max_frame_elapsed_ms"] = elapsed
            with self.subTest(elapsed=elapsed), self.assertRaises(ValueError):
                gate._validate_report(report, expected)
        measured.pop("max_frame_elapsed_ms")
        with self.assertRaisesRegex(ValueError, "must be numeric"):
            gate._validate_report(report, expected)

    def test_candidate_full_y_requires_the_captured_bottom_frame_position(self) -> None:
        candidate = next(path for path in self.report_paths[0] if path.name.startswith("candidate"))
        expected = json_object(gate.read_json(self.expected_paths[0]))
        original = json_object(gate.read_json(candidate))
        gate._validate_report(original, expected)

        for invalid in ("missing", math.nan, 999):
            report = json.loads(json.dumps(original))
            frame = json_object_at(report, "samples", 0, "phases", "full_y", "frame")
            if invalid == "missing":
                frame.pop("scroll_y")
            else:
                frame["scroll_y"] = invalid
            with self.subTest(frame_scroll=invalid), self.assertRaises(ValueError):
                gate._validate_report(report, expected)

        # The legacy baseline has no candidate bottom-frame acceptance contract.
        baseline = next(path for path in self.report_paths[0] if path.name.startswith("baseline"))
        baseline_report = json_object(gate.read_json(baseline))
        json_object_at(
            baseline_report, "samples", 0, "phases", "full_y", "frame"
        ).pop("scroll_y")
        gate._validate_report(baseline_report, expected)
