from __future__ import annotations

import ast
import inspect
from typing import cast
from pathlib import Path
from unittest.mock import patch
import produce_html_performance_evidence as typed_producer
import html_performance_reference as reference
import verify_html_performance_evidence as gate
from performance_test_bindings import patch_evidence
from producer_html_performance_batch_unit_tests_fixture import HtmlPerformanceBatchUnitTestsFixture
from producer_gate_fixture import producer


class HtmlPerformanceBatchUnitTestsEmptyResumeBuildValidationCases(HtmlPerformanceBatchUnitTestsFixture):
    def test_empty_resume_build_validation_checks_arm_roles_and_identity(self) -> None:
        directory = self.root / "empty-build-validation"
        source = producer.write(directory / "source.json", {"head": "a" * 40})
        context = producer.write(directory / "context.json", {"inputs": []})
        artifacts = {role: producer.write(directory / f"{role}.json", {"role": role})
                     for role in ("baseline", "candidate")}
        bundle_path = directory / "bundle"
        producer.write_transport_bundle(bundle_path, "a" * 40, [source, context, *artifacts.values()], [])
        bundle = gate.Bundle(bundle_path)
        receipt: gate.JsonObject = {"source": {"before": source}, "contexts": {"before": context}}
        arms = cast(dict[str, typed_producer.ArmPin], {
            gate.DEFAULT_BASELINE_ARM_ID if role == "baseline" else role: {
                "binary_sha256": role, "source_snapshot_sha256": "snapshot",
                "lock_sha256": "lock", "build_artifact_ref": pin,
            } for role, pin in artifacts.items()
        })

        def validate_proof(_bundle: gate.Bundle, _root: Path, ref: object, role: str,
                           **_kwargs: object) -> gate.JsonObject:
            gate.require(ref == artifacts[role], "build role differs")
            return {"binarySha256": role, "sourceSnapshotSha256": "snapshot", "lockSha256": "lock"}

        with patch.object(reference, "active_reference_at_commit", return_value=None), \
             patch_evidence(gate, "_validate_build_proof", side_effect=validate_proof):
            producer._validate_empty_resume_builds(bundle, self.root, receipt, arms, None, git_query=None)
            baseline = arms[gate.DEFAULT_BASELINE_ARM_ID]
            baseline["build_artifact_ref"] = artifacts["candidate"]
            with self.assertRaisesRegex(ValueError, "build role differs"):
                producer._validate_empty_resume_builds(bundle, self.root, receipt, arms, None, git_query=None)
            baseline["build_artifact_ref"] = artifacts["baseline"]
            baseline["binary_sha256"] = "tampered"
            with self.assertRaisesRegex(ValueError, "resume verified build identity differs"):
                producer._validate_empty_resume_builds(bundle, self.root, receipt, arms, None, git_query=None)

    def test_context_preflight_checks_every_catalog_input_reference(self) -> None:
        keys = ("operationPlanRef", "domStateRef", "operationEvidenceRef", "catalogManifestRef",
                "catalogPlanRef", "catalogCaptureValidationRef", "catalogBinaryProofRef",
                "catalogBuildReportRef", "catalogCaptureBinaryRef", "catalogCurrentBuildReportRef",
                "chromeCaptureRef", "chromeReceiptRef", "fontIdentityRequestRef",
                "fontIdentityResponseRef", "fontIdentityProbeBinary")
        expected: gate.JsonObject = {key: {"path": key, "sha256": key} for key in keys}
        extra: list[gate.JsonObject] = [
            {"path": key, "sha256": key} for key in ("snapshot", "capture", "link", "font")
        ]
        refs = [cast(gate.JsonObject, expected[key]) for key in keys] + extra
        execution: list[gate.JsonObject] = [{"path": name, "sha256": name}
                                            for name in ("binary", "fixture", "lock")]
        refs.extend(execution)
        context: gate.JsonObject = {"inputs": [{**ref, "exists": True} for ref in refs]}
        def validate(value: gate.JsonObject) -> None:
            gate.validate_context_input_refs(value, expected, extra[0], extra[1], [extra[2]], [extra[3]], execution)
        validate(context)
        checked = gate.validate_context_input_refs(context, expected, extra[0], extra[1], [extra[2]], [extra[3]], execution)
        self.assertEqual(checked["binary"]["sha256"], "binary")
        for ref in refs:
            rows = [{**item, "exists": True} for item in refs if item != ref]
            with self.subTest(path=ref["path"]), self.assertRaisesRegex(ValueError, "context is missing"):
                validate({"inputs": rows})
        for change in ({"exists": False}, {"sha256": "different"}):
            rows = [{**ref, "exists": True} for ref in refs]
            rows[0].update(change)
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "context differs"):
                validate({"inputs": rows})

    def test_planned_input_validation_rejects_later_missing_references(self) -> None:
        snapshot: gate.JsonObject = {"path": "snapshot", "sha256": "snapshot"}
        first: gate.JsonObject = {"operationPlanRef": {"path": "first", "sha256": "first"},
                                  "domStateRef": {"path": "dom", "sha256": "dom"}}
        later: gate.JsonObject = {"operationPlanRef": {"path": "later", "sha256": "later"},
                                  "domStateRef": {"path": "dom", "sha256": "dom"}}
        execution: list[gate.JsonObject] = [{"path": name, "sha256": name}
                                            for name in ("binary", "fixture", "lock")]
        refs = [snapshot, cast(gate.JsonObject, first["operationPlanRef"]),
                cast(gate.JsonObject, first["domStateRef"]),
                cast(gate.JsonObject, later["operationPlanRef"]), *execution]
        plans: list[tuple[gate.JsonObject, gate.JsonObject, gate.JsonObject | None,
                          list[gate.JsonObject], list[gate.JsonObject], list[gate.JsonObject]]] = [
            (expected, snapshot, None, [], [], execution) for expected in (first, later)
        ]
        producer._validate_planned_inputs({"inputs": [{**ref, "exists": True} for ref in refs]}, plans)
        for absent in ("later", "binary", "fixture", "lock"):
            context: gate.JsonObject = {"inputs": [{**ref, "exists": True} for ref in refs
                                                   if ref["path"] != absent]}
            with self.subTest(absent=absent):
                with self.assertRaisesRegex(ValueError, "context is missing"):
                    producer._validate_planned_inputs(context, plans)

    def test_producer_unconditionally_validates_all_planned_rows_before_worker_loop(self) -> None:
        parsed = ast.parse(inspect.getsource(producer.produce))
        function = parsed.body[0]
        self.assertIsInstance(function, ast.FunctionDef)
        if not isinstance(function, ast.FunctionDef):
            raise AssertionError("expected producer function")

        def calls(node: ast.AST, name: str) -> bool:
            return any(isinstance(item, ast.Call) and isinstance(item.func, ast.Name)
                       and item.func.id == name for item in ast.walk(node))

        assembly = [index for index, node in enumerate(function.body)
                    if isinstance(node, ast.For) and isinstance(node.iter, ast.Name)
                    and node.iter.id == "all_measurement_rows"
                    and calls(node, "planned_expected")]
        validation = [index for index, node in enumerate(function.body)
                      if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
                      and isinstance(node.value.func, ast.Name)
                      and node.value.func.id == "_validate_planned_inputs"
                      and any(isinstance(arg, ast.Name) and arg.id == "planned_inputs"
                              for arg in node.value.args)]
        worker = [index for index, node in enumerate(function.body)
                  if isinstance(node, ast.For) and isinstance(node.iter, ast.Name)
                  and node.iter.id == "measurement_rows"
                  and calls(node, "_collect_condition_worker_pairs")]
        self.assertEqual(len(assembly), 1)
        self.assertEqual(len(validation), 1)
        self.assertEqual(len(worker), 1)
        self.assertLess(assembly[0], validation[0])
        self.assertLess(validation[0], worker[0])
        self.assertTrue(all(not calls(node, "_collect_condition_worker_pairs")
                            for node in function.body[:validation[0]]))
        row_loop = function.body[assembly[0]]
        self.assertIsInstance(row_loop, ast.For)
        if not isinstance(row_loop, ast.For):
            raise AssertionError("expected planned row loop")
        self.assertFalse(any(isinstance(node, (ast.Break, ast.Continue, ast.Return))
                             for node in ast.walk(row_loop)))
        self.assertTrue(any(isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
                            and isinstance(node.value.func, ast.Attribute)
                            and isinstance(node.value.func.value, ast.Name)
                            and node.value.func.value.id == "planned_inputs"
                            and node.value.func.attr == "append" for node in row_loop.body))
