from __future__ import annotations

import tempfile
from pathlib import Path
from proof_catalog_operation_stream_test_fixture import CatalogOperationStreamTestFixture
from performance_gate_fixture import JsonObject
from performance_gate_fixture import gate
from performance_json_fixture import json_array
from performance_json_fixture import json_object


class CatalogOperationStreamTestRemoteProvenanceRequiresMatchingCases(CatalogOperationStreamTestFixture):
    def test_remote_provenance_requires_matching_transported_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            payload = Path(temporary) / "font"
            payload.write_bytes(b"verified")
            checksum = gate.sha256(payload)
            report: JsonObject = {"fontProvenance": [{"fileBytesVerified": True,
                                   "filePath": "/original-host/font", "fileSha256": checksum}]}
            with self.assertRaisesRegex(ValueError, "provenance input file differs"):
                gate.provenance_file_refs(report)
            def resolve(pin: JsonObject) -> Path:
                self.assertEqual(pin, {"path": "/original-host/font", "sha256": checksum})
                return payload
            self.assertEqual(gate.provenance_file_refs(report, file_resolver=resolve),
                             [{"path": "/original-host/font", "sha256": checksum}])
            payload.write_bytes(b"modified")
            with self.assertRaisesRegex(ValueError, "provenance input file differs"):
                gate.provenance_file_refs(report, file_resolver=resolve)

    def test_mutation_delivery_evidence_is_observation_not_input(self) -> None:
        self.assertEqual(gate.catalog_operation_stream("script-await-mutation-delivery", {
            "delivery": "mutation-observer",
            "state": {"before": ["initial"], "after": ["mutation"]},
        }), [])

    def test_settled_mutation_evidence_matches_fixture_state_and_raw_report(self) -> None:
        evidence, expected = self.settled_mutation_evidence()
        self.assertEqual(gate.catalog_operation_stream(
            "script-await-mutation-delivery", evidence, expected, expected), [])

    def test_settled_mutation_rejects_malformed_or_unbound_evidence(self) -> None:
        evidence, expected = self.settled_mutation_evidence()
        json_array(evidence["steps"])[0] = {
            "kind": "generic-observation", "stateBefore": expected, "stateAfter": expected,
        }
        with self.assertRaisesRegex(ValueError, "fixture callback log"):
            gate.catalog_operation_stream("script-await-mutation-delivery", evidence,
                                          expected, expected)

        evidence, expected = self.settled_mutation_evidence()
        json_array(evidence["steps"]).append({
            "kind": "session-load-settled-observer-state",
            "stateBefore": expected, "stateAfter": expected,
        })
        with self.assertRaisesRegex(ValueError, "fixture callback log"):
            gate.catalog_operation_stream("script-await-mutation-delivery", evidence,
                                          expected, expected)

        evidence, expected = self.settled_mutation_evidence()
        json_object(evidence["state"])["after"] = {"log": ["wrong"]}
        with self.assertRaisesRegex(ValueError, "fixture callback log"):
            gate.catalog_operation_stream("script-await-mutation-delivery", evidence,
                                          expected, expected)

    def test_settled_mutation_rejects_raw_state_and_other_operation_kind(self) -> None:
        evidence, expected = self.settled_mutation_evidence()
        with self.assertRaisesRegex(ValueError, "fixture callback log"):
            gate.catalog_operation_stream("script-await-mutation-delivery", evidence,
                                          expected, {"log": ["wrong"]})
        with self.assertRaisesRegex(ValueError, "observation/reopen"):
            gate.catalog_operation_stream("script-load-observe", evidence, expected, expected)

    def test_fixture_expected_observer_log_comes_from_pinned_fixture_json(self) -> None:
        fixture = Path(__file__).parents[2] / "tests/fixtures/html/aspects/script-observers.html"
        self.assertEqual(gate._fixture_expected_state(fixture), [
            "takeRecords", "mutation", "resize", "intersection",
        ])

    def test_filled_save_replays_only_observed_pointer_and_text_steps(self) -> None:
        input_steps = self.pointer_steps()
        save_steps = [dict(step, targetNodeId=8, x=30.0, y=40.0) for step in self.pointer_steps()]
        steps = [*input_steps, {"kind": "text", "targetNodeId": 7,
                                "text": "架空の名称", "before": "", "after": "架空の名称"},
                 *save_steps]
        stream = gate.catalog_operation_stream("input-state-filled-save", {"steps": steps})
        self.assertEqual([item["kind"] for item in stream], [
            "pointer_move", "pointer_down", "pointer_up", "text",
            "pointer_move", "pointer_down", "pointer_up",
        ])

    def test_missing_observed_key_up_fails_closed(self) -> None:
        evidence = self.script_event_evidence()
        json_array(evidence["events"]).pop(3)
        with self.assertRaisesRegex(ValueError, "omits or reorders"):
            gate.catalog_operation_stream("script-real-events", evidence)

    def test_script_real_events_replays_exact_ordered_dispatch_trace(self) -> None:
        evidence = self.script_event_evidence()
        expected = {"result": "capture>bubble>input>capture>bubble>submit", "key": "Shift"}
        stream = gate.catalog_operation_stream("script-real-events", evidence, expected, expected)
        self.assertEqual([item["kind"] for item in stream], [
            "pointer_move", "pointer_down", "pointer_up", "text", "key_down", "key_up",
            "pointer_move", "pointer_down", "pointer_up",
        ])
        self.assertEqual(stream[3]["text"], "入力")
        self.assertEqual(stream[4]["key"], "Shift")
        self.assertEqual(stream[5]["key"], "Shift")
