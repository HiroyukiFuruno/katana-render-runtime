from __future__ import annotations

import json
from verify_html_performance_evidence import Bundle
from performance_gate_fixture import JsonObject
from proof_performance_evidence_transport import TransportFixture
from performance_gate_fixture import gate
from performance_json_fixture import json_array
from performance_json_fixture import json_object


class BaselineFixture(TransportFixture):
    def _noncomparable_baseline_fixture(
        self, label: str, *, stderr: bytes | None = None,
        group_closed: bool = True, actual_exit: int = 1,
    ) -> tuple[Bundle, JsonObject, JsonObject, JsonObject, JsonObject]:
        parent = "reference-parent-371274ed"
        expected = json.loads(self.expected_paths[0].read_text())
        arms = json_object(expected["arms"])
        arms[parent] = arms.pop("baseline-0.4.23")
        expected["referenceParent"] = {
            "role": parent, "referenceKind": "correct-parent-source",
            "publishedSdk": False, "armId": parent,
        }
        expected["catalogCondition"] = {
            "condition_id": "navigation/top/1280x900@1",
            "case_id": "navigation-top", "state": "top",
            "operation_kind": "navigation",
            "fixture_path": str(self.root / "tests/fixtures/html/interaction-fidelity.html"),
        }
        expected["operationPlanRef"] = self.plan_pin
        expected["operationEvidenceRef"] = self.dom_pin
        report = json.loads(self.report_paths[0][0].read_text())
        failure: JsonObject = {
            "status": "nonComparable",
            "reason": "known baseline fragment navigation refusal",
            "conditionId": "navigation/top/1280x900@1", "fragment": "#a",
            "sample": 0, "attempt": 1, "actualExit": 1,
            "errorType": "CalledProcessError",
        }
        report.update(
            arm=parent, measurement_executed=False, sample_count=0, samples=[],
            operation_evidence_ref=self.dom_pin,
            condition_id="navigation/top/1280x900@1", case_id="navigation-top",
            state="top", operation_kind="navigation",
            catalog_condition=expected["catalogCondition"], failure=failure,
        )
        report_ref = self.add_file(
            f"/captured/{label}/baseline-0.json", f"noncomparable/{label}/baseline-0.json",
            report,
        )
        executable = self.binary_refs["baseline"]["path"]
        output = report_ref["path"]
        row: JsonObject = {
            "arm": "baseline", "pair_index": 0, "executable": executable,
            "output": output, "workerLoads": [], "load_ratio_before": 0.1,
            "load_ratio_after": 0.1, "failedWorkerLoads": [{"before": 0.1, "after": 0.1}],
            "status": "nonComparable", "failure": failure,
        }
        attempt = self._noncomparable_worker_attempt(
            label, row, expected, actual_exit=actual_exit,
            stderr=stderr, group_closed=group_closed,
        )
        row["workerAttempts"] = [attempt]
        self.save_transport()
        return gate.Bundle(self.bundle), expected, row, report, failure

    def _noncomparable_worker_attempt(
        self, label: str, row: JsonObject, expected: JsonObject, *,
        actual_exit: int, stderr: bytes | None, group_closed: bool,
    ) -> JsonObject:
        stdout = self.add_file(f"/captured/{label}/stdout.raw",
                               f"noncomparable/{label}/stdout.raw", b"")
        diagnostic = (stderr if stderr is not None else
                      b'Error: RuntimeFailure { error: "navigation is not allowed: #a" }\n')
        stderr_ref = self.add_file(f"/captured/{label}/stderr.raw",
                                   f"noncomparable/{label}/stderr.raw", diagnostic)
        viewport = json_object(expected["viewport"])
        lifecycle = {
            "role": "worker", "identity": {"pid": 4242}, "exitCode": actual_exit,
            "groupClosed": group_closed, "rawFdsClosed": True,
            "failure": None, "cleanupFailure": None,
            "argv": [row["executable"], "--worker", "0",
                     json_object(expected["catalogCondition"])["fixture_path"],
                     row["output"], json_object(expected["operationPlanRef"])["path"],
                     str(viewport["width"]), str(viewport["height"]), str(viewport["scale"])],
            "raw": [stdout, stderr_ref],
        }
        lifecycle_ref = self.add_file(f"/captured/{label}/lifecycle.json",
                                      f"noncomparable/{label}/lifecycle.json", lifecycle)
        expected_arms = json_object(expected["arms"])
        binary_sha = json_object(expected_arms["reference-parent-371274ed"])["binary_sha256"]
        attempt: JsonObject = {
            "sample": 0, "attempt": 1, "actualExit": actual_exit,
            "workerStarted": True, "accepted": False,
            "reason": "worker command exited nonzero",
            "binarySha256Before": binary_sha, "binarySha256After": binary_sha,
            "loadRatioBefore": 0.1, "loadRatioAfter": 0.1,
            "lifecycle": lifecycle_ref,
        }
        record = self.add_file(f"/captured/{label}/attempt.json",
                               f"noncomparable/{label}/attempt.json", attempt)
        return {**attempt, "attemptRecord": record}

    def _summary_validation_fixture(
        self, *, field: str, value: int,
    ) -> tuple[Bundle, list[JsonObject]]:
        source_pair = gate._object(gate.read_json(self.expected_paths[0])["sourcePair"], "source pair")
        self.transport["attempts"] = []
        for index in range(84):
            condition_id = f"paired-condition-{index}"
            expected = {"catalogCondition": {"condition_id": condition_id},
                        "sourcePair": {"before": source_pair["before"]}}
            refs = [
                self.add_file(
                    f"/captured/summary/{field}/{index}/{name}.json",
                    f"summary/{field}/{index}/{name}.json", payload,
                )
                for name, payload in (("expected", expected), ("result", {}), ("manifest", {}))
            ]
            json_array(self.transport["attempts"]).append(
                {"expected": refs[0], "result": refs[1], "pairManifest": refs[2]}
            )
        summaries: list[JsonObject] = []
        for index in range(72):
            summaries.append({
                "catalogCondition": {"condition_id": f"paired-condition-{index}"},
                "comparisonStatus": "paired", "candidateSamples": 25,
                "sampleRecords": 50, "phaseRecords": len(gate.PHASES) * 50,
            })
        for condition_id in gate.NON_COMPARABLE_BASELINE_FRAGMENT_FAILURES:
            summaries.append({
                "catalogCondition": {"condition_id": condition_id},
                "comparisonStatus": "nonComparable", "candidateSamples": 25,
                "sampleRecords": 25, "phaseRecords": len(gate.PHASES) * 25,
            })
        summaries[0][field] = value
        self.save_transport()
        return gate.Bundle(self.bundle), summaries
