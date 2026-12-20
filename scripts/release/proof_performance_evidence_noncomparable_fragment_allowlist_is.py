from __future__ import annotations

import json
from performance_gate_fixture import JsonObject
from proof_performance_evidence_test_fixture import PerformanceEvidenceTestFixture
from performance_json_fixture import actual_catalog_operation_kinds
from performance_gate_fixture import gate
from performance_json_fixture import json_array
from performance_json_fixture import json_object
from performance_json_fixture import json_object_at


class PerformanceEvidenceTestNoncomparableFragmentAllowlistIsCases(PerformanceEvidenceTestFixture):
    def test_noncomparable_fragment_allowlist_is_exact_and_parent_bound(self) -> None:
        parent = "reference-parent-371274ed"
        reference_parent = {"role": parent, "referenceKind": "correct-parent-source",
                            "publishedSdk": False, "armId": parent}
        operation_kinds = actual_catalog_operation_kinds()
        self.assertEqual(len(operation_kinds), 84)
        for condition_id, fragment in gate.NON_COMPARABLE_BASELINE_FRAGMENT_FAILURES.items():
            operation_kind = operation_kinds[condition_id]
            expected_operation_kind = (
                "navigation-all-pointer-clicks"
                if condition_id.startswith("navigation/all-toc-links/")
                else "navigation-pointer-click"
            )
            expected = {"referenceParent": reference_parent,
                        "catalogCondition": {"condition_id": condition_id,
                                             "operation_kind": operation_kind}}
            with self.subTest(condition_id=condition_id):
                self.assertEqual(operation_kind, expected_operation_kind)
                self.assertEqual(gate.non_comparable_baseline_fragment(expected), fragment)
        condition_id = next(iter(gate.NON_COMPARABLE_BASELINE_FRAGMENT_FAILURES))
        expected = {"referenceParent": reference_parent,
                    "catalogCondition": {"condition_id": condition_id,
                                         "operation_kind": "navigation"}}
        with self.assertRaisesRegex(ValueError, "reference parent contract identity differs"):
            gate.non_comparable_baseline_fragment({
                **expected, "referenceParent": {**reference_parent, "publishedSdk": True},
            })
        self.assertIsNone(gate.non_comparable_baseline_fragment({
            **expected, "catalogCondition": {**expected["catalogCondition"],
                                             "operation_kind": "static"},
        }))

    def test_noncomparable_fragment_rejects_generic_navigation_kind(self) -> None:
        parent = "reference-parent-371274ed"
        condition_id = next(iter(gate.NON_COMPARABLE_BASELINE_FRAGMENT_FAILURES))
        expected = {
            "referenceParent": {"role": parent, "referenceKind": "correct-parent-source",
                                "publishedSdk": False, "armId": parent},
            "catalogCondition": {"condition_id": condition_id,
                                 "operation_kind": "navigation"},
        }
        self.assertIsNone(gate.non_comparable_baseline_fragment(expected))

    def test_noncomparable_baseline_attempt_requires_exact_closed_fragment_refusal(self) -> None:
        bundle, expected, row, report, failure = self._noncomparable_baseline_fixture("valid")
        gate._validate_noncomparable_baseline_order(
            bundle, expected, row, report, 0, "#a", failure,
        )
        invalid_cases = (
            ("stderr", {"stderr": b'navigation is not allowed: #other\n'}),
            ("lifecycle", {"group_closed": False}),
            ("exit", {"actual_exit": 7}),
        )
        for label, options in invalid_cases:
            with self.subTest(label=label), self.assertRaises(ValueError):
                bundle, expected, row, report, failure = self._noncomparable_baseline_fixture(
                    label, **options,
                )
                gate._validate_noncomparable_baseline_order(
                    bundle, expected, row, report, 0, "#a", failure,
                )

    def test_noncomparable_candidate_report_keeps_all_samples_under_three_seconds(self) -> None:
        expected = json.loads(self.expected_paths[0].read_text())
        identity = {
            "condition_id": "navigation/top/1280x900@1", "case_id": "navigation-top",
            "state": "top", "operation_kind": "navigation",
        }
        evidence_ref = {"path": "/captured/operation.json", "sha256": "d" * 64}
        expected["catalogCondition"] = identity
        expected["operationEvidenceRef"] = evidence_ref
        report = json.loads(next(
            path for path in self.report_paths[0] if path.name.startswith("candidate")
        ).read_text())
        report.update(
            condition_id=identity["condition_id"], case_id=identity["case_id"],
            state=identity["state"], operation_kind=identity["operation_kind"],
            operation_evidence_ref=evidence_ref, catalog_condition=identity,
        )
        for sample in json_array(report["samples"]):
            json_object(sample)["catalog_condition"] = {
                "profile": "catalog-plan84", **identity,
                "operation_evidence_sha256": evidence_ref["sha256"],
            }
        arm, samples = gate._validate_report(report, expected)
        self.assertEqual((arm, len(samples)), ("candidate", 5))
        invalid = json.loads(json.dumps(report))
        json_object_at(invalid, "samples", 0, "phases", "warm_open")["elapsed_ms"] = 3000
        with self.assertRaisesRegex(ValueError, "under 3000 ms"):
            gate._validate_report(invalid, expected)
        invalid = json.loads(json.dumps(report))
        invalid["sample_count"] = 4
        with self.assertRaisesRegex(ValueError, "sample_count does not match samples"):
            gate._validate_report(invalid, expected)

    def test_attempt_validation_rejects_noncomparable_endpoint_and_candidate_count_mutations(self) -> None:
        self.mutate_json(
            self.result_paths[0], lambda result: result.update(
                sourceBeforeEqualsEnd=False, comparisonStatus="nonComparable",
            ),
        )
        endpoint_attempt = json_object(json_array(self.transport["attempts"])[0])
        with self.assertRaisesRegex(ValueError, "measurement/endpoint proof absent or false: sourceBeforeEqualsEnd"):
            gate.validate_attempt(gate.Bundle(self.bundle), self.root, endpoint_attempt)
        self.mutate_json(
            self.result_paths[0], lambda result: result.update(
                sourceBeforeEqualsEnd=True, comparisonStatus="paired",
            ),
        )

        candidate = next(
            path for path in self.report_paths[0] if path.name.startswith("candidate")
        )

        def remove_candidate_sample(report: JsonObject) -> None:
            json_array(report["samples"]).pop()
            report["sample_count"] = 4

        self.mutate_report(candidate, remove_candidate_sample)
        attempt = json_object(json_array(self.transport["attempts"])[0])
        with self.assertRaisesRegex(ValueError, "actual five samples required"):
            gate.validate_attempt(gate.Bundle(self.bundle), self.root, attempt)
