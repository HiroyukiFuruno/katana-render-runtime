from __future__ import annotations

import platform
import tempfile
import unittest
from pathlib import Path
import html_performance_frozen_binary as binary_freeze
import verify_html_performance_evidence as gate
from producer_transport_bundle_unit_tests_fixture import TransportBundleUnitTestsFixture
from producer_gate_fixture import producer


class TransportBundleUnitTestsTransportCopiesReadonlySystemCases(TransportBundleUnitTestsFixture):
    @unittest.skipUnless(platform.system() == "Darwin", "macOS system-volume transport")
    def test_transport_copies_readonly_system_volume_file_without_changing_source(self) -> None:
        source = Path("/System/Library/CoreServices/SystemVersion.plist").resolve()
        before = source.lstat()
        checksum = gate.sha256(source)
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary).resolve() / "system-version-copy.plist"
            producer._clone_transport_file(source, target, checksum)
            after = source.lstat()
            self.assertEqual(binary_freeze.file_identity(before), binary_freeze.file_identity(after))
            self.assertEqual(before.st_mode, after.st_mode)
            self.assertNotEqual((before.st_dev, before.st_ino),
                                (target.stat().st_dev, target.stat().st_ino))
            self.assertEqual(gate.sha256(target), checksum)
            self.assertEqual(gate.sha256(source), checksum)
            with self.assertRaises(ValueError):
                producer._clone_transport_file(source, target, checksum)
