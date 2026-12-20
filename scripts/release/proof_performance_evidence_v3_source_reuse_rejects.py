from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path
from typing import cast
from unittest.mock import Mock
from unittest.mock import patch
from performance_test_bindings import patch_evidence
from performance_gate_fixture import JsonObject
from proof_performance_evidence_test_fixture import PerformanceEvidenceTestFixture
from performance_gate_fixture import gate
from performance_json_fixture import json_array_at


class PerformanceEvidenceTestV3SourceReuseRejectsCases(PerformanceEvidenceTestFixture):
    def test_v3_source_reuse_rejects_changed_current_build_identity(self) -> None:
        from html_performance_source_reuse import SourceReuseContext

        context = SourceReuseContext(self.head, self.head, {}, (), False)
        expected: JsonObject = {"sourcePair": {"schema": "krr-html-performance-source-epoch-v3"},
                                "endpointRefs": {"before": "before", "end": "end"}}
        bundle = Mock(spec=gate.Bundle)
        bundle.manifest = {"head": self.head, "attempts": [{"expected": "expected", "result": "result"}]}
        bundle.json.side_effect = lambda key: expected if key == "expected" else {}
        bundle.relative_reference.return_value = {"path": "/current", "sha256": "a" * 64}
        keys = ("binarySha256", "lockSha256", "cargoExecutableSha256", "rustcExecutableSha256",
                "buildEnvironmentSha256", "toolVersions", "cargoConfigPins", "cargoLauncher",
                "rustcLauncher", "guardPython")
        old: JsonObject = {key: "original" for key in keys}
        manifest_sha = gate.sha256(self.bundle / "bundle.json")
        with (patch_evidence(gate, "Bundle", return_value=bundle),
              patch_evidence(gate, "_verified_reuse_context", return_value=context),
              patch_evidence(gate, "_verified_v3_reuse_context", return_value=context),
              patch_evidence(gate, "_verify", return_value={}),
              patch_evidence(gate, "_require_formal_release_result"),
              patch_evidence(gate, "_v3_origin_and_endpoints", return_value=(context, old))):
            for key in ("binarySha256", "lockSha256", "cargoConfigPins", "buildEnvironmentSha256"):
                with self.subTest(key=key), \
                     patch_evidence(gate, "_validate_build_proof", return_value={**old, "head": self.head, key: "changed"}):
                    with self.assertRaisesRegex(ValueError, "measured and current build differ: " + key):
                        gate.verify_source_reuse(self.bundle, self.root, manifest_sha, self.bundle,
                                                 manifest_sha, "artifact", "a" * 64)

    def test_formal_catalog_dispatch_requires_exact84_and_catalog_binding(self) -> None:
        attempts: list[JsonObject] = [{"expected": f"attempt-{index}"} for index in range(84)]
        gate._require_catalog_attempt_set(attempts, {"catalogCondition": {"condition_id": "first"}})
        with self.assertRaisesRegex(ValueError, "all 84 catalog conditions"):
            gate._require_catalog_attempt_set(attempts[:-1], {"catalogCondition": {}})
        with self.assertRaisesRegex(ValueError, "catalog-bound current-source evidence"):
            gate._require_catalog_attempt_set(attempts, {})

    def test_injected_git_query_transports_real_fixture_queries(self) -> None:
        calls: list[tuple[tuple[str, ...], bytes | None, bool]] = []

        def query(root: Path, args: tuple[str, ...] | list[str], input_bytes: bytes | None,
                  text: bool) -> str | bytes:
            calls.append((tuple(args), input_bytes, text))
            command = ["git", "-C", str(root), *args]
            if input_bytes is None:
                output: object = subprocess.check_output(command, text=text)
            else:
                output = subprocess.check_output(command, input=input_bytes, text=text)
            if text and isinstance(output, str):
                return output
            if not text and isinstance(output, bytes):
                return output
            raise AssertionError("real Git query returned unexpected output type")

        self.assertEqual(gate._verify_legacy_diagnostic(self.bundle, self.root, git_query=query)["checks"], 60)
        self.assertTrue(any(args == ("cat-file", "--batch") and input_bytes is not None and not text
                            for args, input_bytes, text in calls))
        self.assertTrue(any(args == ("ls-tree", "-r", "-z", "HEAD") and not text
                            for args, _, text in calls))

    def test_absent_evidence_fails(self) -> None:
        with self.assertRaises(OSError):
            gate._verify_legacy_diagnostic(self.bundle / "absent", self.root)

    def test_only_one_viewport_fails(self) -> None:
        self.transport["attempts"] = json_array_at(self.transport, "attempts")[:1]
        self.save_transport()
        self.reject()

    def test_stale_head_fails(self) -> None:
        self.transport["head"] = "0" * 40
        self.save_transport()
        self.reject()

    def test_shared_source_checks_each_inventory_and_rejects_foreign_source(self) -> None:
        before = gate.read_json(self.bundle / "0/before.json")
        records = gate.current_source(self.root, before)
        shared = gate.SharedCurrentSource(self.root, self.head, records, Path(cast(str, before["root"])))
        self.assertEqual(gate._shared_current_source(self.root, before, shared), records)
        for field, replacement in (("head", "0" * 40), ("root", "relative"),
                                   ("trackedPaths", []), ("untrackedPaths", ["unknown"])):
            changed = dict(before)
            changed[field] = replacement
            with self.subTest(field=field), self.assertRaises(ValueError):
                gate._shared_current_source(self.root, changed, shared)
        changed = dict(before)
        changed["files"] = []
        with self.assertRaises(ValueError):
            gate._shared_current_source(self.root, changed, shared)
        with self.assertRaises(ValueError):
            gate._shared_current_source(self.root.parent, before, shared)

    def test_shared_source_does_not_skip_later_snapshot_validation(self) -> None:
        bundle = gate.Bundle(self.bundle)
        expected = bundle.json(gate._object(gate._objects(bundle.manifest["attempts"], "attempts")[0],
                                            "first attempt")["expected"])
        pair = gate._object(expected["sourcePair"], "source pair")
        before = bundle.json(pair["before"])
        shared = gate.SharedCurrentSource(self.root, self.head, gate.current_source(self.root, before),
                                          Path(cast(str, before["root"])))
        gate.source_contract(bundle, self.root, expected, shared_source=shared)
        original = bundle.json
        snapshot_ref = pair["snapshot"]
        def changed_snapshot(reference: object) -> JsonObject:
            value = original(reference)
            return {**value, "digest": "0" * 64} if reference == snapshot_ref else value
        with patch.object(bundle, "json", side_effect=changed_snapshot), self.assertRaisesRegex(ValueError, "snapshot digest differs"):
            gate.source_contract(bundle, self.root, expected, shared_source=shared)

    def test_current_source_change_and_untracked_extra_fail(self) -> None:
        (self.root / "source.rs").write_text("changed")
        self.reject()
        (self.root / "source.rs").write_text("fn main() {}\n")
        (self.root / "extra.rs").write_text("extra")
        self.reject()

    def test_self_consistent_dirty_inventory_cannot_bind_old_head(self) -> None:
        path = self.bundle / "0/before.json"
        before = gate.read_json(path)
        changed = b"fn main() { println!(\"dirty\"); }\n"
        (self.root / "source.rs").write_bytes(changed)
        row = next(r for r in before["files"] if r["path"].endswith("/source.rs"))
        row.update(sha256=hashlib.sha256(changed).hexdigest(), size=len(changed))
        with self.assertRaisesRegex(ValueError, "dirty or untracked"):
            gate.current_source(self.root, before)
        (self.root / "source.rs").write_text("fn main() {}\n")
        with self.assertRaisesRegex(ValueError, "committed HEAD blobs"):
            gate.current_source(self.root, before)

    def test_endpoint_false_fails(self) -> None:
        self.mutate_json(self.result_paths[0], lambda v: v.update(sourceBeforeEqualsEnd=False))
        self.reject()
