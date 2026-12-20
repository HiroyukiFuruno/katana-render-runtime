from __future__ import annotations

from typing import cast
import tempfile
from pathlib import Path
import produce_html_performance_evidence as typed_producer
import html_performance_reference as reference
import verify_html_performance_evidence as gate
from producer_catalog_producer_operation_test_fixture import CatalogProducerOperationTestFixture
from producer_gate_fixture import producer


class CatalogProducerOperationTestReferenceParentArmKeepsCases(CatalogProducerOperationTestFixture):
    def test_reference_parent_arm_keeps_original_source_role_and_snapshot(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            baseline_binary = root / "baseline"
            candidate_binary = root / "candidate"
            baseline_binary.write_bytes(b"baseline")
            candidate_binary.write_bytes(b"candidate")
            parent = reference.ReferenceParentProof(
                reference.REFERENCE_ROLE, "candidate", "3" * 40,
                "a" * 64, gate.sha256(baseline_binary), reference.PARENT_LOCK_SHA256,
                "d" * 64, "e" * 64, "f" * 64, (),
                root / "parent-build.json", baseline_binary,
            )
            contract = reference.reference_parent_contract(parent)
            builds = {
                "baseline": producer.ArmBuildResult([], baseline_binary,
                                                     gate.sha256(baseline_binary), {}, []),
                "candidate": producer.ArmBuildResult([], candidate_binary,
                                                      gate.sha256(candidate_binary), {}, []),
            }
            refs: dict[str, typed_producer.FilePin] = {
                arm: {"path": str(root / (arm + ".json")), "sha256": "b" * 64}
                for arm in builds
            }
            arms = producer.expected_arm_pins(
                builds, "c" * 64, refs, reference_parent=parent,
                reference_contract=contract,
            )
            self.assertEqual(set(arms), {reference.REFERENCE_ROLE, "candidate"})
            self.assertEqual(arms[reference.REFERENCE_ROLE]["source_snapshot_sha256"], "a" * 64)
            self.assertEqual(arms[reference.REFERENCE_ROLE]["lock_sha256"], reference.PARENT_LOCK_SHA256)
            self.assertEqual(arms["candidate"]["source_snapshot_sha256"], "c" * 64)
            self.assertEqual(arms["candidate"]["lock_sha256"], gate.LOCK_SHA)
            fresh_contract: gate.JsonObject = {"role": "fresh-history-source-record",
                "armId": "fresh-history-source-record", "recordId": "record",
                "referenceKind": "fresh-history-source", "originalArm": "candidate", "publishedSdk": False}
            builds["baseline"] = builds["baseline"]._replace(proof={"lockSha256": "d" * 64})
            fresh_arms = producer.expected_arm_pins(
                builds, "c" * 64, refs, reference_contract=fresh_contract,
                fresh_snapshot_sha256="e" * 64, fresh_lock_sha256="d" * 64)
            self.assertEqual(fresh_arms["fresh-history-source-record"]["lock_sha256"], "d" * 64)
            with self.assertRaisesRegex(ValueError, "fresh reference build lock differs"):
                producer.expected_arm_pins(builds, "c" * 64, refs, reference_contract=fresh_contract,
                                           fresh_snapshot_sha256="e" * 64, fresh_lock_sha256="0" * 64)
            self.assertEqual(fresh_arms["fresh-history-source-record"]["source_snapshot_sha256"], "e" * 64)
            self.assertEqual(fresh_arms["candidate"]["source_snapshot_sha256"], "c" * 64)
            self.assertEqual(fresh_arms["fresh-history-source-record"]["binary_sha256"], gate.sha256(baseline_binary))

    def test_planned_reference_binary_requires_exact_authenticated_transport(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            physical = root / "transported"
            alias = root / "alias"
            physical.write_bytes(b"binary")
            alias.write_bytes(b"binary")
            sha = gate.sha256(physical)
            logical = str(root / "original")
            frozen = {"path": logical, "sha256": sha}
            binary: gate.JsonObject = {"path": str(physical), "sha256": sha}
            parent = reference.ReferenceParentProof(
                reference.REFERENCE_ROLE, "candidate", "3" * 40, "a" * 64, sha, gate.LOCK_SHA,
                "d" * 64, "e" * 64, "f" * 64, (reference.FilePin(logical, sha),),
                root / "build", physical, transport_sources=((logical, physical),))
            producer._validate_planned_executable({"frozenBinary": frozen}, binary, reference_proof=parent)
            with self.assertRaises(ValueError):
                producer._validate_planned_executable(
                    {"frozenBinary": {**frozen, "sha256": "invalid"}}, binary, reference_proof=parent)
            for changed in (parent._replace(transport_sources=((logical, alias),)),
                            parent._replace(dependency_refs=()),
                            parent._replace(binary_sha256="0" * 64)):
                with self.subTest(changed=changed), self.assertRaisesRegex(ValueError, "planned executable differs"):
                    producer._validate_planned_executable({"frozenBinary": frozen}, binary, reference_proof=changed)
            with self.assertRaisesRegex(ValueError, "planned executable differs"):
                producer._validate_planned_executable({"frozenBinary": frozen}, binary)
            with self.assertRaisesRegex(ValueError, "planned executable differs"):
                producer._validate_planned_executable({"frozenBinary": frozen},
                    {"path": str(alias), "sha256": sha}, reference_proof=parent)
            physical.write_bytes(b"tampered")
            with self.assertRaisesRegex(ValueError, "planned executable differs"):
                producer._validate_planned_executable({"frozenBinary": frozen}, binary, reference_proof=parent)

    def test_resume_worker_roles_accept_two_layer_authenticated_transport_only(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            original = root / "original-worker"
            original.write_bytes(b"baseline-worker")
            frozen: typed_producer.FilePin = {"path": str(original), "sha256": gate.sha256(original)}
            first = root / "history-bundle"
            producer.write_transport_bundle(first, "a" * 40, [frozen], [])
            first_bundle = gate.Bundle(first)
            physical = first_bundle.file(frozen)
            worker: gate.JsonObject = {"path": str(physical), "sha256": frozen["sha256"]}
            parent = reference.ReferenceParentProof(
                reference.REFERENCE_ROLE, "candidate", "a" * 40, "a" * 64,
                frozen["sha256"], gate.LOCK_SHA, "b" * 64, "c" * 64, "d" * 64,
                (reference.FilePin(frozen["path"], frozen["sha256"]),), root / "build", physical,
                transport_sources=((frozen["path"], physical),))
            baseline_artifact = producer.write(root / "baseline.json", {"frozenBinary": frozen})
            candidate_file = root / "candidate"
            candidate_file.write_bytes(b"candidate-worker")
            candidate: typed_producer.FilePin = {"path": str(candidate_file), "sha256": gate.sha256(candidate_file)}
            candidate_artifact = producer.write(root / "candidate.json", {"frozenBinary": candidate})
            second = root / "measurement-bundle"
            producer.write_transport_bundle(second, "a" * 40,
                [frozen, cast(typed_producer.FilePin, worker), candidate, baseline_artifact, candidate_artifact], [],
                source_paths={frozen["path"]: physical})
            bundle = gate.Bundle(second)
            self.assertNotEqual(str(physical), str(bundle.file(frozen)))
            baseline: typed_producer.ArmPin = {"binary_sha256": frozen["sha256"],
                "source_snapshot_sha256": "a" * 64, "lock_sha256": gate.LOCK_SHA,
                "build_artifact_ref": baseline_artifact}
            candidate_arm: typed_producer.ArmPin = {**baseline, "binary_sha256": candidate["sha256"],
                                                    "build_artifact_ref": candidate_artifact}
            arms = {gate.DEFAULT_BASELINE_ARM_ID: baseline, "candidate": candidate_arm}
            expected: gate.JsonObject = {"arms": arms}
            receipt: gate.JsonObject = {"buildArtifacts": {"baseline": baseline_artifact,
                                                            "candidate": candidate_artifact}}
            context: gate.JsonObject = {"systemWorkers": {"baseline": {"worker": worker},
                "candidate": {"worker": candidate}}, "epochOrigin": {"artifact": candidate_artifact}}
            producer._validate_resume_worker_roles(bundle, receipt, expected, arms, context, parent)
            alias = root / "same-bytes-alias"
            alias.write_bytes(b"baseline-worker")
            workers = gate._object(context["systemWorkers"], "workers")
            workers["baseline"] = {"worker": {"path": str(alias), "sha256": frozen["sha256"]}}
            with self.assertRaises(ValueError):
                producer._validate_resume_worker_roles(bundle, receipt, expected, arms, context, parent)
            workers["baseline"] = {"worker": candidate}
            with self.assertRaises(ValueError):
                producer._validate_resume_worker_roles(bundle, receipt, expected, arms, context, parent)
            workers["baseline"] = {"worker": worker}
            bundle.file(frozen).write_bytes(b"tampered")
            with self.assertRaises(ValueError):
                producer._validate_resume_worker_roles(bundle, receipt, expected, arms, context, parent)
