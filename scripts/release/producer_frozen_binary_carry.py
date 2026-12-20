from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
import produce_html_performance_evidence as typed_producer
import verify_html_performance_evidence as gate


class FrozenBinaryCarryUnitTests(unittest.TestCase):
    def test_expected_arm_keeps_the_build_checksum_and_rejects_later_changes(self) -> None:
        with tempfile.TemporaryDirectory(prefix="performance-carry-unit-") as directory:
            binary = Path(directory).resolve() / "binary"
            binary.write_bytes(b"original build")
            checksum = gate.sha256(binary)
            build = typed_producer.ArmBuildResult([], binary, checksum, {}, [])
            build_ref: dict[str, typed_producer.FilePin] = {
                "baseline": {"path": "/build-artifact.json", "sha256": "a" * 64}}
            expected = typed_producer.expected_arm_pins({"baseline": build}, "snapshot", build_ref)
            self.assertEqual(expected["baseline-0.4.23"]["binary_sha256"], checksum)
            self.assertEqual(expected["baseline-0.4.23"]["source_snapshot_sha256"], "snapshot")
            self.assertEqual(expected["baseline-0.4.23"]["lock_sha256"], gate.LOCK_SHA)
            for method in ("write", "replace"):
                with self.subTest(method=method):
                    if method == "write":
                        binary.write_bytes(b"different measurement binary")
                    else:
                        replacement = binary.with_name("replacement")
                        replacement.write_bytes(b"replaced measurement binary")
                        replacement.replace(binary)
                    self.assertNotEqual(gate.sha256(binary), checksum)
                    for validate in (
                        lambda: typed_producer.expected_arm_pins({"baseline": build}, "snapshot", build_ref),
                        lambda: typed_producer.require_frozen_binary(build),
                    ):
                        with self.assertRaisesRegex(ValueError, "frozen build binary changed"):
                            validate()
            self.assertEqual(expected["baseline-0.4.23"]["binary_sha256"], checksum)
