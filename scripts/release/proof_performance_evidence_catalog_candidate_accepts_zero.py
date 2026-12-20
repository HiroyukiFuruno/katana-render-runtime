from __future__ import annotations

import json
from proof_performance_evidence_test_fixture import PerformanceEvidenceTestFixture
from performance_gate_fixture import gate
from performance_json_fixture import json_array_at
from performance_json_fixture import json_object
from performance_json_fixture import json_object_at


class PerformanceEvidenceTestCatalogCandidateAcceptsZeroCases(PerformanceEvidenceTestFixture):
    def test_catalog_candidate_accepts_zero_span_at_the_actual_bottom(self) -> None:
        candidate = next(path for path in self.report_paths[0] if path.name.startswith("candidate"))
        report = json.loads(json.dumps(gate.read_json(candidate)))
        expected = json.loads(json.dumps(gate.read_json(self.expected_paths[0])))
        identity = {
            "condition_id": "zero-span-condition",
            "case_id": "zero-span-case",
            "state": "initial",
            "operation_kind": "none",
        }
        evidence_ref = {"path": "/captured/operation.json", "sha256": "d" * 64}
        expected["catalogCondition"] = identity
        expected["operationEvidenceRef"] = evidence_ref
        report.update(
            condition_id=identity["condition_id"],
            case_id=identity["case_id"],
            state=identity["state"],
            operation_kind=identity["operation_kind"],
            operation_evidence_ref=evidence_ref,
            catalog_condition=identity,
        )
        sample_condition = {
            "profile": "catalog-plan84",
            **identity,
            "operation_evidence_sha256": evidence_ref["sha256"],
        }
        for sample in json_array_at(report, "samples"):
            sample_object = json_object(sample)
            sample_object["catalog_condition"] = sample_condition
            sample_viewport = json_object(sample_object["viewport"])
            full_y = json_object_at(sample_object, "phases", "full_y")
            full_y.update(
                elapsed_ms=0,
                actual_bottom=True,
                scroll_steps=0,
                max_scroll=0,
                final_scroll_y=0,
                max_frame_elapsed_ms=0,
            )
            frame = json_object(full_y["frame"])
            frame.update(
                scroll_y=0,
                content_height=sample_viewport["height"],
                viewport=sample_viewport,
            )
        gate._validate_report(report, expected)
        self.assertEqual(
            gate.aggregate_reports([report], expected)["phases"]["full_y"]["elapsed_ms"][
                "median"
            ],
            0,
        )

        for field, invalid in (
            ("actual_bottom", False),
            ("scroll_steps", 1),
            ("max_scroll", 1),
            ("final_scroll_y", 1),
            ("max_frame_elapsed_ms", 1),
        ):
            invalid_report = json.loads(json.dumps(report))
            invalid_full_y = json_object_at(
                invalid_report, "samples", 0, "phases", "full_y"
            )
            invalid_full_y[field] = invalid
            invalid_frame = json_object(invalid_full_y["frame"])
            if field in ("max_scroll", "final_scroll_y"):
                invalid_frame["scroll_y"] = 1
            elif field == "scroll_steps":
                invalid_full_y.update(max_scroll=1, final_scroll_y=1)
                invalid_frame["scroll_y"] = 1
            with self.subTest(no_scroll_evidence=field), self.assertRaises(ValueError):
                gate._validate_report(invalid_report, expected)

        for phase in set(gate.PHASES) - {"full_y"}:
            invalid_report = json.loads(json.dumps(report))
            measured = json_object_at(invalid_report, "samples", 0, "phases", phase)
            if phase in ("post_operation", "same_session_resize"):
                measured = json_object(measured["measurement"])
            measured["elapsed_ms"] = 0
            with self.subTest(zero_elapsed_phase=phase), self.assertRaisesRegex(
                ValueError, "must be finite and positive"
            ):
                gate._validate_report(invalid_report, expected)

        for sample in json_array_at(report, "samples"):
            json_object_at(sample, "phases", "full_y")["elapsed_ms"] = 10
        full_y = json_object_at(report, "samples", 0, "phases", "full_y")
        for invalid_steps in (-1, 1):
            full_y["scroll_steps"] = invalid_steps
            with self.subTest(scroll_steps=invalid_steps), self.assertRaisesRegex(
                ValueError, "full-Y span incomplete"
            ):
                gate._validate_report(report, expected)

        for sample in json_array_at(report, "samples"):
            full_y = json_object_at(sample, "phases", "full_y")
            full_y.update(scroll_steps=0, max_scroll=1, final_scroll_y=1)
            json_object(full_y["frame"])["scroll_y"] = 1
        with self.assertRaisesRegex(ValueError, "full-Y span incomplete"):
            gate._validate_report(report, expected)
