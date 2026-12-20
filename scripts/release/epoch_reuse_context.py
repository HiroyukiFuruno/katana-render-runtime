from __future__ import annotations


import html_performance_epoch_reuse as epoch
import verify_html_performance_evidence as gate
from epoch_reuse_fixture import EpochFixture
from performance_test_bindings import patch_evidence


class EpochContextCases(EpochFixture):
    def test_projection_authenticates_refs_and_binds_unknown_context(self) -> None:
        context: gate.JsonObject = {
            "inputs": [{**pin, "exists": True} for pin in self.pins.values()]
                      + [{"path": "/unknown", "sha256": "f" * 64, "exists": True}],
            "toolContext": {**self.declared()["tool_context"], "rustc": "rustc", "cargo": "cargo"},
        }
        expected: gate.JsonObject = {
            "operationPlanRef": self.pins["fixture"], "domStateRef": self.pins["fixture"],
            "fixture_sha256": self.pins["fixture"]["sha256"],
            "catalogCondition": {"fixture_path": self.pins["fixture"]["path"]},
            "sourcePair": {"before": self.pins["source-before"]},
            "arms": {
                "baseline-0.4.23": {"binary_sha256": self.pins["baseline"]["sha256"],
                                    "build_artifact_ref": self.pins["baseline-proof"]},
                "candidate": {"binary_sha256": self.pins["candidate"]["sha256"],
                              "build_artifact_ref": self.pins["candidate-proof"]},
            },
        }
        for key in ("catalogManifestRef", "catalogPlanRef", "catalogCaptureValidationRef",
                    "catalogBinaryProofRef", "catalogBuildReportRef", "catalogCaptureBinaryRef",
                    "catalogCurrentBuildReportRef", "chromeCaptureRef", "chromeReceiptRef",
                    "fontIdentityRequestRef", "fontIdentityResponseRef", "fontIdentityProbeBinary",
                    "operationEvidenceRef"):
            expected[key] = self.pins["resource"]
        with patch_evidence(gate, "LOCK_SHA", self.pins["lock"]["sha256"]):
            result = epoch.declared_from_authenticated_refs(
                self.bundle, self.bundle.directory, context, expected, self.pins["snapshot"],
                self.pins["resource"], [], {"image": self.pins["resource"]},
                {"font": self.pins["font"]}, self.declared()["workers"],
                {"producer": self.pins["program"]},
            )
            self.assertIn(str(self.pins["fixture"]["path"]), result["declared"]["inputs"])
            self.assertNotIn(str(self.pins["snapshot"]["path"]), result["declared"]["inputs"])
            self.assertEqual(result["operational_pins"]["sourceSnapshot"], self.pins["snapshot"])
            self.assertEqual(result["operational_pins"]["stateRef"], self.pins["state"])
            self.assertNotEqual(self.pins["candidate"], self.pins["candidate-proof"])
            self.assertNotEqual(self.pins["snapshot"], self.pins["program"])
            self.assertEqual(result["declared"]["programs"]["producer"], self.pins["program"])
            self.assertNotIn(str(self.pins["state"]["path"]), result["declared"]["inputs"])
            bad_context = {**context, "inputs": [
                ({**pin, "sha256": "0" * 64} if pin["path"] == self.pins["state"]["path"] else pin)
                for pin in [{**value, "exists": True} for value in self.pins.values()]
            ]}
            missing_tool = {**context, "toolContext": self.declared()["tool_context"]}
            with self.assertRaisesRegex(ValueError, "epoch tool context is incomplete"):
                epoch.declared_from_authenticated_refs(
                    self.bundle, self.bundle.directory, missing_tool, expected, self.pins["snapshot"],
                    self.pins["resource"], [], {"image": self.pins["resource"]},
                    {"font": self.pins["font"]}, self.declared()["workers"],
                    {"producer": self.pins["program"]},
                )
            with self.assertRaisesRegex(ValueError, "capacity context differs"):
                epoch.declared_from_authenticated_refs(
                    self.bundle, self.bundle.directory, bad_context, expected, self.pins["snapshot"],
                    self.pins["resource"], [], {"image": self.pins["resource"]},
                    {"font": self.pins["font"]}, self.declared()["workers"],
                    {"producer": self.pins["program"]},
                )
            epoch.compare_epoch_projections(self.bundle, result, self.bundle, result)
            forged: epoch.EpochProjection = {**result, "operational_digest": "0" * 64}
            with self.assertRaisesRegex(ValueError, "operational role inventory differs"):
                epoch.compare_epoch_projections(self.bundle, result, self.bundle, forged)
            original_digest = result["unclassified_context_digest"]
            context["inputs"] = [{**pin, "exists": True} for pin in self.pins.values()]
            changed = epoch.declared_from_authenticated_refs(
                self.bundle, self.bundle.directory, context, expected, self.pins["snapshot"],
                self.pins["resource"], [], {"image": self.pins["resource"]},
                {"font": self.pins["font"]}, self.declared()["workers"],
                {"producer": self.pins["program"]},
            )
            self.assertNotEqual(original_digest, changed["unclassified_context_digest"])
            with self.assertRaisesRegex(ValueError, "epoch role or unclassified context differs"):
                epoch.compare_epoch_projections(self.bundle, result, self.bundle, changed)
            with self.assertRaises(ValueError):
                epoch.declared_from_authenticated_refs(
                    self.bundle, self.bundle.directory, context, expected, self.pins["snapshot"],
                    None, [], {"image": self.pins["resource"]}, {}, self.declared()["workers"],
                    {"producer": self.pins["program"]},
                )
            with self.assertRaisesRegex(ValueError, "program source snapshot differs"):
                epoch.declared_from_authenticated_refs(
                    self.bundle, self.bundle.directory, context, expected, self.pins["snapshot"],
                    self.pins["resource"], [], {"image": self.pins["resource"]},
                    {"font": self.pins["font"]}, self.declared()["workers"],
                    {"producer": self.pins["font"]},
                )
