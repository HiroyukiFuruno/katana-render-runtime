from __future__ import annotations

import io
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch
from collections.abc import Sequence
import html_performance_reference as reference
import verify_html_performance_evidence as gate
from producer_catalog_producer_operation_test_fixture import CatalogProducerOperationTestFixture
from producer_gate_fixture import producer


class CatalogProducerOperationTestReferenceParentLoaderForwardsCases(CatalogProducerOperationTestFixture):
    def test_reference_parent_loader_forwards_query_and_all_dependency_refs(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            wrapper = root / "wrapper.json"
            build = root / "build.json"
            binary = root / "binary"
            dependency = root / "dependency.raw"
            wrapper.write_text("{}")
            build.write_text("{}")
            binary.write_bytes(b"binary")
            dependency.write_bytes(b"dependency")
            proof = reference.ReferenceParentProof(
                reference.REFERENCE_ROLE, "candidate", "3" * 40,
                "a" * 64, gate.sha256(binary), gate.LOCK_SHA,
                "d" * 64, gate.sha256(build), gate.sha256(wrapper),
                (reference.FilePin(str(dependency), gate.sha256(dependency)),),
                build, binary,
            )

            def query(root: Path, args: Sequence[str], input_bytes: bytes | None,
                      text: bool) -> str:
                if root != Path(temporary).resolve() or input_bytes is not None or not text:
                    raise ValueError("unexpected Git query context")
                if tuple(args) == ("rev-parse", "HEAD"):
                    return "3" * 40
                if tuple(args) == ("ls-tree", "--name-only", "3" * 40, "--", reference.HISTORY_PATH):
                    return ""
                raise ValueError("unexpected Git query")

            with patch.object(reference, "load_reference_parent_proof",
                              return_value=proof) as loader:
                _, contract, _, refs = producer.load_reference_parent(
                    root, wrapper, gate.sha256(wrapper), git_query=query,
                )
            self.assertIsNotNone(loader.call_args.kwargs["git_query"])
            self.assertEqual(contract["dependencyRefs"],
                             [{"path": str(dependency), "sha256": gate.sha256(dependency)}])
            self.assertEqual({pin["path"] for pin in refs},
                             {str(wrapper), str(dependency)})

    def test_full_cli_holds_canonical_locks_during_production(self) -> None:
        for diagnostic in (False, True):
            with self.subTest(diagnostic_only=diagnostic), \
                 tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary).resolve()
                output = root / "tmp/evidence"
                capacity = root / "capacity.json"
                manifest = root / "catalog-stage90-captures.json"

                def assert_lock_is_held(*_args: object, _root: Path = root,
                                         **_kwargs: object) -> None:
                    with self.assertRaisesRegex(RuntimeError, "another local review is active"):
                        with producer.candidate_build_locks(_root):
                            self.fail("full producer entered without the canonical lock")

                argv = [
                    "produce_html_performance_evidence.py", "--repo", str(root),
                    "--output", str(output), "--capacity-binding", str(capacity),
                    "--capacity-binding-sha256", "e" * 64, "--catalog-plan", str(manifest),
                ]
                if diagnostic:
                    argv.append("--diagnostic-only")
                with patch.object(sys, "argv", argv), \
                     patch.object(producer, "produce", side_effect=assert_lock_is_held):
                    producer.main()

    def test_candidate_build_cli_forwards_pinned_capacity_without_catalog(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            output = root / "tmp/candidate-build"
            capacity = root / "capacity.json"
            with patch.object(sys, "argv", [
                "produce_html_performance_evidence.py", "--repo", str(root),
                "--output", str(output), "--capacity-binding", str(capacity),
                "--capacity-binding-sha256", "c" * 64, "--candidate-build-only",
            ]), patch.object(sys, "stdout", io.StringIO()), \
                 patch.object(producer, "produce_candidate_build_proof",
                              return_value={"buildProofValidated": True}) as run:
                producer.main()
            run.assert_called_once_with(root, output, capacity, "c" * 64)

    def test_candidate_build_cli_rejects_existing_review_lock(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            with producer.candidate_build_locks(root):
                with self.assertRaisesRegex(RuntimeError, "another local review is active"):
                    with producer.candidate_build_locks(root):
                        self.fail("competing candidate producer entered its critical section")

    def test_producer_reuses_strict_observed_pointer_mapping(self) -> None:
        evidence: gate.JsonObject = {"steps": [
            {"kind": kind, "targetNodeId": 4, "x": 14.0, "y": 22.0}
            for kind in ("move", "down", "up")
        ], "hashBefore": "", "hashAfter": "#a", "destination": "#a"}
        stream = producer._catalog_operation_stream("navigation-pointer-click", evidence)
        self.assertEqual([item["kind"] for item in stream],
                         ["pointer_move", "pointer_down", "pointer_up"])
        self.assertEqual(stream[0]["x"], 14.0)

    def test_unknown_catalog_kind_fails_before_any_build(self) -> None:
        with self.assertRaisesRegex(ValueError, "unsupported finite catalog operation"):
            producer._catalog_operation_stream("future-operation", {"steps": []})
