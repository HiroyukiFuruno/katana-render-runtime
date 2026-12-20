from __future__ import annotations

import copy
import json
import html_performance_frozen_binary as binary_freeze
import produce_html_performance_evidence as typed_producer
import verify_html_performance_evidence as gate
from performance_test_bindings import patch_evidence
from producer_capacity_binding_unit_tests_fixture import CapacityBindingUnitTestsFixture


class CapacityBindingUnitTestsActualArtifactsRejectIdentityCases(CapacityBindingUnitTestsFixture):
    def test_actual_artifacts_reject_identity_profile_features_paths_and_cardinality(self) -> None:
        for arm in ("baseline", "candidate"):
            expected = self.expected(arm)
            events = self.arm_events(arm)
            selected, proof = typed_producer.cargo_build_artifacts(b"\n".join(json.dumps(e).encode() for e in events), expected, self.target)
            self.assertEqual(selected, self.target / "release/krr-html-performance-harness")
            self.assertEqual(gate._object(proof["buildFinished"], "finished")["success"], True)
            cases: list[tuple[int, str, object]] = []
            for index in (0, 1):
                cases.extend([(index, "package_id", "other"), (index, "manifest_path", str(self.root / "Cargo.toml")),
                              (index, "profile", {"opt_level": "0", "test": False}),
                              (index, "profile", {"opt_level": "3", "test": True}),
                              (index, "profile", {"opt_level": "3", "test": 0}), (index, "fresh", 1),
                              (index, "features", ["wrong"]), (index, "target", []),
                              (index, "target", {"name": "wrong"})])
            cases.extend([(0, "executable", str(self.cargo)), (0, "filenames", []),
                          (0, "features", ["baseline", "candidate"]), (1, "executable", str(self.cargo)),
                          (2, "success", 1), (2, "success", False)])
            for index, field, value in cases:
                changed = copy.deepcopy(events)
                changed[index][field] = value
                with self.subTest(arm=arm, index=index, field=field), self.assertRaises((ValueError, KeyError)):
                    typed_producer.cargo_build_artifacts(b"\n".join(json.dumps(e).encode() for e in changed), expected, self.target)
            for changed in ([events[0], events[2]], [events[1], events[2]], events[:-1],
                            [*events[:-1], events[0], events[-1]], [*events[:-1], events[1], events[-1]],
                            [*events, events[-1]], [events[-1], *events[:-1]]):
                with self.subTest(arm=arm, cardinality=changed), self.assertRaises(ValueError):
                    typed_producer.cargo_build_artifacts(b"\n".join(json.dumps(e).encode() for e in changed), expected, self.target)

    def test_artifact_reader_allows_removed_target_but_live_freeze_rejects_it(self) -> None:
        expected = self.expected("candidate")
        events = self.arm_events("candidate")
        executable = self.target / "release/krr-html-performance-harness"
        executable.unlink()
        selected, _ = typed_producer.cargo_build_artifacts(
            b"\n".join(json.dumps(event).encode() for event in events), expected, self.target,
        )
        self.assertEqual(selected, executable)
        self.assertFalse(executable.exists())
        with self.assertRaisesRegex(ValueError, "selected binary must be a canonical regular file"):
            binary_freeze.freeze_binary(selected, self.root / "tmp/missing-target/frozen")

    def test_observed_candidate_version_cannot_replace_fixed_lock_binding(self) -> None:
        metadata = self.arm_metadata("candidate")
        gate._objects(metadata["packages"], "unit packages")[1]["version"] = "9.0.0"
        (self.root / "Cargo.toml").write_text('[workspace.package]\nversion="9.0.0"\n')
        self.assertEqual(gate.sha256(self.harness / "Cargo.lock"), self.lock_sha)
        with patch_evidence(gate, "LOCK_SHA", self.lock_sha), self.assertRaisesRegex(ValueError, "fixed lock"):
            typed_producer.expected_build(self.root, self.harness, "candidate", metadata, self.environment)
        self.assertFalse(self.commands)

    def test_boolean_guard_success_rejects_before_binary_freeze(self) -> None:
        with self.assertRaisesRegex(ValueError, "integer"):
            self.invoke(guard_exit=False)
        self.assertTrue((self.root / "tmp/builds/baseline/cargo.jsonl").is_file())
        self.assertFalse((self.root / "tmp/builds/baseline/binary").exists())

    def test_raw_json_shape_duplicate_keys_and_nonterminal_output_are_rejected(self) -> None:
        expected = self.expected()
        events = b"\n".join(json.dumps(e).encode() for e in self.arm_events("baseline"))
        for prefix in (b"[proc-macro] emitted helper text", b"[warning: generated shim]", b"[1, raw expansion]"):
            with self.subTest(bracket_output=prefix):
                selected, proof = typed_producer.cargo_build_artifacts(prefix + b"\n" + events, expected, self.target)
                self.assertEqual(selected, self.target / "release/krr-html-performance-harness")
                self.assertEqual(gate._object(proof["buildFinished"], "finished")["success"], True)
        invalid = [b"", b"{", b"[]\n" + events, b"[{}]\n" + events,
                   b"true\n" + events, b'"scalar"\n' + events, b"0\n" + events,
                   b'{"reason":true}\n' + events,
                   b'{"reason":"compiler-message","reason":"compiler-message"}\n' + events,
                   events + b"\nmacro output after completion", events + b'\n{"reason":"compiler-message"}']
        for raw in invalid:
            with self.subTest(raw=raw), self.assertRaises((ValueError, KeyError)):
                typed_producer.cargo_build_artifacts(raw, expected, self.target)
        self.invoke()
        directory = self.root / "tmp/builds/baseline"
        self.assertTrue((directory / "cargo.jsonl").read_bytes().startswith(b"macro output preserved\n"))
        self.assertEqual((directory / "guard-cargo.stderr").read_bytes(), b'{"guard":"report"}\nCargo stderr\n')
        self.assertEqual((directory / "binary/krr-html-performance-harness").read_bytes(), b"unit binary")
        self.assertNotIn("--no-deps", self.commands[0])
        self.assertIn("--message-format=json", self.commands[3])
        self.assertNotIn("--print-json", self.commands[3])
