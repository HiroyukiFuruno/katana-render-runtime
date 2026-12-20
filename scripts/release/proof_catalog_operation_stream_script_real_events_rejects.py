from __future__ import annotations

from proof_catalog_operation_stream_test_fixture import CatalogOperationStreamTestFixture
from performance_gate_fixture import gate
from performance_json_fixture import json_array
from performance_json_fixture import json_object


class CatalogOperationStreamTestScriptRealEventsRejectsCases(CatalogOperationStreamTestFixture):
    def test_script_real_events_rejects_missing_reordered_extra_and_mismatched_evidence(self) -> None:
        evidence = self.script_event_evidence()
        evidence["events"] = json_array(evidence["events"])[:3] + json_array(evidence["events"])[4:]
        with self.assertRaisesRegex(ValueError, "omits or reorders"):
            gate.catalog_operation_stream("script-real-events", evidence)

        evidence = self.script_event_evidence()
        json_array(evidence["steps"])[5], json_array(evidence["steps"])[4] = (
            json_array(evidence["steps"])[4], json_array(evidence["steps"])[5],
        )
        with self.assertRaisesRegex(ValueError, "dispatch order"):
            gate.catalog_operation_stream("script-real-events", evidence)

        evidence = self.script_event_evidence()
        json_array(evidence["steps"]).append({"kind": "key_up", "targetNodeId": 7, "key": "Shift"})
        with self.assertRaisesRegex(ValueError, "dispatch order"):
            gate.catalog_operation_stream("script-real-events", evidence)

        evidence = self.script_event_evidence()
        json_object(json_array(evidence["events"])[3])["targetNodeId"] = 8
        with self.assertRaisesRegex(ValueError, "bind to the observed dispatch"):
            gate.catalog_operation_stream("script-real-events", evidence)

        evidence = self.script_event_evidence()
        json_object(json_array(evidence["steps"])[5])["stateAfter"] = {"value": "wrong"}
        with self.assertRaisesRegex(ValueError, "state differs"):
            gate.catalog_operation_stream("script-real-events", evidence)

        evidence = self.script_event_evidence()
        json_array(evidence["events"])[2], json_array(evidence["events"])[3] = (
            json_array(evidence["events"])[3], json_array(evidence["events"])[2],
        )
        with self.assertRaisesRegex(ValueError, "omits or reorders"):
            gate.catalog_operation_stream("script-real-events", evidence)

        evidence = self.script_event_evidence()
        evidence["delivery"] = "unknown"
        with self.assertRaisesRegex(ValueError, "fresh fixture load"):
            gate.catalog_operation_stream("script-real-events", evidence)

        evidence = self.script_event_evidence()
        evidence["unexpected"] = True
        with self.assertRaisesRegex(ValueError, "fresh fixture load"):
            gate.catalog_operation_stream("script-real-events", evidence)

        evidence = self.script_event_evidence()
        with self.assertRaisesRegex(ValueError, "operation state differs"):
            gate.catalog_operation_stream("script-real-events", evidence,
                                          {"result": "different"},
                                          {"result": "different"})

    def test_all_toc_replays_actual_anchor_pointer_trace_without_invented_scroll(self) -> None:
        stream = gate.catalog_operation_stream("navigation-all-pointer-clicks", self.toc_evidence())
        self.assertEqual(len(stream), 9)
        self.assertEqual([item["kind"] for item in stream], [
            "pointer_move", "pointer_down", "pointer_up",
            "pointer_move", "pointer_down", "pointer_up",
            "pointer_move", "pointer_down", "pointer_up",
        ])

    def test_all_toc_rejects_hash_frame_source_capture_and_pointer_mismatch(self) -> None:
        evidence = self.toc_evidence()
        json_object(json_array(evidence["links"])[1])["hashBefore"] = "#c"
        with self.assertRaisesRegex(ValueError, "hash transition"):
            gate.catalog_operation_stream("navigation-all-pointer-clicks", evidence)

        evidence = self.toc_evidence()
        link = json_object(json_array(evidence["links"])[0])
        json_object(link["frame"])["scrollY"] = 10.0
        with self.assertRaisesRegex(ValueError, "frame/scroll"):
            gate.catalog_operation_stream("navigation-all-pointer-clicks", evidence)

        evidence = self.toc_evidence()
        json_object(json_array(evidence["links"])[0])["sourceSha256"] = "b" * 64
        with self.assertRaisesRegex(ValueError, "source differs"):
            gate.catalog_operation_stream("navigation-all-pointer-clicks", evidence)

        evidence = self.toc_evidence()
        json_object(json_array(evidence["links"])[2])["capturePath"] = "/captures/toc-1.png"
        with self.assertRaisesRegex(ValueError, "separate capture"):
            gate.catalog_operation_stream("navigation-all-pointer-clicks", evidence)

        evidence = self.toc_evidence()
        json_array(evidence["steps"])[1] = dict(json_object(json_array(evidence["steps"])[1]), x=-1.0)
        with self.assertRaisesRegex(ValueError, "top-level steps"):
            gate.catalog_operation_stream("navigation-all-pointer-clicks", evidence)

    def test_pointer_trace_cannot_be_replaced_by_generic_steps(self) -> None:
        malformed = self.pointer_steps()
        malformed[1]["targetNodeId"] = 8
        with self.assertRaisesRegex(ValueError, "target or coordinates differ"):
            gate.catalog_operation_stream("navigation-pointer-click", {"steps": malformed})
