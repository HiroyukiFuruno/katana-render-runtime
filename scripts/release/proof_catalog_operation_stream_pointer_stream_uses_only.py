from __future__ import annotations

import tempfile
from pathlib import Path
from proof_catalog_operation_stream_test_fixture import CatalogOperationStreamTestFixture
from performance_gate_fixture import JsonObject
from performance_gate_fixture import gate
from performance_json_fixture import json_object_at


class CatalogOperationStreamTestPointerStreamUsesOnlyCases(CatalogOperationStreamTestFixture):
    def test_pointer_stream_uses_only_observed_target_coordinates(self) -> None:
        stream = gate.catalog_operation_stream("input-state-selected", {
            "steps": self.pointer_steps(),
        })
        self.assertEqual([item["kind"] for item in stream],
                         ["pointer_move", "pointer_down", "pointer_up"])
        self.assertEqual(stream[0]["x"], 12.5)
        self.assertEqual(stream[1]["button"], 0)

    def test_pointer_stream_accepts_only_physically_present_optional_frame_trace(self) -> None:
        steps = self.pointer_steps()
        frame = {"generation": 2, "contentHeight": 100.0, "scrollY": 0}
        for step in steps:
            step["preFrame"] = frame
            step["postFrame"] = frame
        stream = gate.catalog_operation_stream("input-state-selected", {"steps": steps})
        self.assertEqual(len(stream), 3)

    def test_pointer_frame_accepts_both_observed_producer_shapes(self) -> None:
        for frame in (
            {"generation": 2, "contentHeight": 100.0, "scrollY": 0.0},
            {"generation": 2, "scrollY": 0.0},
        ):
            steps = self.pointer_steps()
            for step in steps:
                step["preFrame"] = frame
                step["postFrame"] = frame
            with self.subTest(frame=frame):
                self.assertEqual(len(gate.catalog_operation_stream(
                    "input-state-selected", {"steps": steps})), 3)

    def test_pointer_frame_rejects_negative_nonfinite_and_unknown_fields(self) -> None:
        invalid_frames = (
            {"generation": 2, "contentHeight": -1.0, "scrollY": 0.0},
            {"generation": 2, "contentHeight": float("nan"), "scrollY": 0.0},
            {"generation": 2, "contentHeight": 100.0, "scrollY": -1.0},
            {"generation": 2, "contentHeight": 100.0, "scrollY": 0.0, "extra": True},
        )
        for frame in invalid_frames:
            steps = self.pointer_steps()
            for step in steps:
                step["preFrame"] = frame
                step["postFrame"] = frame
            with self.subTest(frame=frame), self.assertRaisesRegex(ValueError, "frame identity"):
                gate.catalog_operation_stream("input-state-selected", {"steps": steps})

    def test_static_load_does_not_create_an_input_stream(self) -> None:
        self.assertEqual(gate.catalog_operation_stream(
            "load-and-observe-target", {"delivery": "session-load"}), [])

    def test_settled_timer_is_a_close_reopen_operation(self) -> None:
        evidence = self.settled_timer_evidence()
        expected = "microtask>ready>timer"
        self.assertEqual(gate.catalog_operation_stream(
            "script-await-timer-microtask", evidence, expected, expected), [])

    def test_settled_timer_rejects_dispatch_claims_and_state_drift(self) -> None:
        evidence = self.settled_timer_evidence()
        json_object_at(evidence, "steps", 0)["timerRan"] = True
        expected = "microtask>ready>timer"
        with self.assertRaisesRegex(ValueError, "settled timer operation"):
            gate.catalog_operation_stream("script-await-timer-microtask", evidence, expected, expected)

        evidence = self.settled_timer_evidence()
        json_object_at(evidence, "state")["after"] = "wrong"
        expected = "microtask>ready>timer"
        with self.assertRaisesRegex(ValueError, "settled timer operation"):
            gate.catalog_operation_stream("script-await-timer-microtask", evidence, expected, expected)

    def test_timer_dispatch_still_emits_advance_time(self) -> None:
        evidence = {
            "steps": [{
                "kind": "host-time-advance", "elapsedMs": 25,
                "timerRan": True, "microtaskCheckpoint": "runtime-advance-timers",
            }],
        }
        self.assertEqual(gate.catalog_operation_stream(
            "script-await-timer-microtask", evidence),
            [{"kind": "advance_time", "elapsed_ms": 25}])

    def test_resource_settlement_replays_only_verified_loaded_state(self) -> None:
        state = {"state": "loaded", "fonts": "ready"}
        evidence = {
            "schema": "krr-html84-operation-evidence-v1",
            "kind": "script-await-resource-font", "status": "observed",
            "sourceSha256Before": "a" * 64, "sourceSha256After": "a" * 64,
            "preFrame": {"generation": 1, "scrollY": 0},
            "postFrame": {"generation": 1, "scrollY": 0},
            "target": {"visible": True, "nodeId": 1, "selector": "#state"},
            "state": {"before": state, "after": state},
            "steps": [{"kind": "session-load-settled-resource-state",
                       "stateBefore": state, "stateAfter": state}],
            "delivery": "session-load-settled",
        }
        self.assertEqual(gate.catalog_operation_stream(
            "script-await-resource-font", evidence, state, state), [])
        step: JsonObject = json_object_at(evidence, "steps", 0)
        step["stateAfter"] = {"state": "wrong"}
        with self.assertRaisesRegex(ValueError, "settled resource state"):
            gate.catalog_operation_stream("script-await-resource-font", evidence, state, state)

    def test_provenance_files_are_bound_and_tampering_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "resource.bin"
            path.write_bytes(b"verified")
            checksum = gate.sha256(path)
            report: JsonObject = {
                "resourceProvenance": {
                    "inventoryComplete": True,
                    "requests": [{"bodyPath": str(path), "bytesSha256": checksum}],
                },
                "fontProvenance": [{
                    "fileBytesVerified": True,
                    "filePath": str(path),
                    "fileSha256": checksum,
                }],
            }
            self.assertEqual(gate.provenance_file_refs(report), [
                {"path": str(path), "sha256": checksum},
            ])
            path.write_bytes(b"tampered")
            with self.assertRaisesRegex(ValueError, "provenance input file differs"):
                gate.provenance_file_refs(report)
